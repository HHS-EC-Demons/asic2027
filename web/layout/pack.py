"""packs a finished layout for our page, every gate, every wire and what each gate computes

usage pack.py RUN CELLS.lib CELLS.gds OUT CELLS.lef MEMORY.lef...
"""

import collections
import gzip
import json
import os
import re
import struct
import sys

import prove
import read
import shapes
import walk

NAME = "tt_um_hhs_asic2027"
SITE, ROW = 480, 3780  # nanometres
NONE = 0xFFFF
SKIP = ("fill", "decap")
SHARED, UNKNOWN = 255, 254  # who a flip-flop works for, if not one thread
EDGE = 100  # shapes start this far left of and below their cell, in 5 nanometres
LAYER = ("active", "gate", "contact", "metal", "n", "p")  # a transistor is drawn where its gate crosses
VDD, VSS, ALONE, INSIDE = 13, 14, 15, 16  # numbers of nodes in a cell, after 8 inputs and 5 outputs


def short(kind):
    return kind.replace("sg13cmos5l_", "")


def role(kind):
    for name in ("dfrb", "lgcp", "tie", "antenna", *SKIP):
        if short(kind).startswith(name):
            return {"dfrb": "flop", "lgcp": "clock gate", "decap": "fill"}.get(name, name)
    return "gate"


def middle(x, y, size, metal, turn):
    """middle of a pin once its cell is placed and turned"""
    _, x0, y0, x1, y1 = metal
    px, py = (x0 + x1) / 2, (y0 + y1) / 2
    if turn in ("S", "FN"):
        px = size[0] - px
    if turn in ("S", "FS"):
        py = size[1] - py
    return x + round(px * 1000), y + round(py * 1000)


def buses(pins):
    """pins of a block or a chip as name to nets, lowest bit first"""
    out = collections.defaultdict(dict)
    for pin, net in pins:
        name, _, bit = pin.rstrip("]").partition("[")
        out[name][int(bit or 0)] = net
    return {name: [bits.get(i, NONE) for i in range(max(bits) + 1)] for name, bits in out.items()}


def kinds_of(placed):
    return [k for k, _ in collections.Counter(c[3] for c in placed).most_common()]


class Stream:
    """named runs of numbers, one after another in one file"""

    def __init__(self):
        self.parts = []

    def add(self, name, code, values):
        self.parts.append((name, code, struct.pack(f"<{len(values)}{code}", *values), len(values)))

    def save(self, path, head):
        body, at = b"", 0
        head["parts"] = {}
        for name, code, data, n in self.parts:
            data += b"\0" * (-len(data) % 4)
            head["parts"][name] = [code, at, n]
            body += data
            at += len(data)
        text = json.dumps(head, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        whole = struct.pack("<I", len(text)) + text + body
        packed = gzip.compress(whole, 9, mtime=0)
        open(path, "wb").write(packed)
        print(f"{len(whole)} bytes, {len(packed)} packed")
        print(f"  head {len(gzip.compress(text, 9))}")
        for name, _, data, n in self.parts:
            print(f"  {name} {n} values, {len(gzip.compress(data, 9))} packed")


def owner(net, width):
    """thread a flip-flop belongs to, by name of its net"""
    found = re.search(r"\bslot\[(\d+)\]", net or "") or re.search(r"\bctxs\[(\d+)\]", net or "")
    if not found:
        return UNKNOWN if re.fullmatch(r"_\d+_", net or "_0_") else SHARED
    return int(found[1]) // (width if "ctxs" in found[0] else 1)


def register(number, name, bits, width=0, low=0):
    """nets of one register in every thread, lowest bit first, some have names from a bus all threads share"""
    out = collections.defaultdict(lambda: [NONE] * bits)
    for net, n in number.items():
        if found := re.search(rf"\bslot\[(\d+)\]\.t\.{name}\[(\d+)\]$", net):
            out[int(found[1])][int(found[2])] = n
        elif width and (found := re.search(r"\bctxs\[(\d+)\]$", net)):
            thread, bit = divmod(int(found[1]), width)
            if low <= bit < low + bits:
                out[thread][bit - low] = n
    return [out[i] for i in range(max(out, default=-1) + 1)]


def below(name):
    """bits that lie below one register in `ctx` of src/thread.v"""
    text = open("src/thread.v").read()
    wide = {n: int(top or 0) + 1 for top, some in re.findall(r"^  reg +(?:\[ *(\d+):0\] *)?([\w, ]+);", text, re.M) for n in some.split(", ")}
    kept = re.search(r"assign ctx = \{(.*?)\}", text)[1].split(", ")
    return sum(wide[n] for n in kept[kept.index(name) + 1:])


def drawn(kinds, sizes, logic, gds):
    """boxes of every kind of cell with layer and node of each, transistors last, and nodes on both sides of these"""
    polygons, box, what, node, side, counts, wrong = shapes.cells(gds), [], [], [], [], [], []
    for kind in kinds:
        pins = {n: [[round(v * 200) for v in m[1:]] for m in p["metal"]] for n, p in sizes[kind]["pins"].items()}
        code = {"VDD": VDD, "VSS": VSS, None: ALONE}
        code |= {n: i for i, n in enumerate(logic[kind]["in"])}
        code |= {n: 8 + i for i, n in enumerate(logic[kind]["out"])}
        inside = iter(range(INSIDE, 256))
        number = lambda n: code[n] if n in code else code.setdefault(n, next(inside))
        parts, fets = shapes.describe(polygons[kind], pins)
        for layer, *place, n in parts + [("p" if p else "n", *place, gate) for place, gate, _, _, p in fets]:
            box += [max(0, v + EDGE) for v in place]
            what.append(LAYER.index(layer))
            node.append(number(n))
        side += [number(n) for f in fets for n in f[2:4]]
        counts.append((len(parts) + len(fets), len(fets)))
        if role(kind) in ("gate", "flop", "clock gate") and not prove.right(role(kind), fets, logic[kind]):
            wrong.append(short(kind))
    checked = sum(role(k) in ("gate", "flop", "clock gate") for k in kinds)
    if wrong:
        raise SystemExit(f"transistors found in {', '.join(wrong)} compute something else than their library promises")
    print("transistors of all", checked, "kinds of cells compute what their library promises")
    return box, what, node, side, counts


def main(made, lib, gds, out, *lefs):
    sizes, logic = {}, read.liberty(lib)
    for path in lefs:
        sizes |= read.lef(path)
    final = f"{made}/runs/wokwi/final"
    die, cells, nets, pins = read.layout(f"{final}/def/{NAME}.def")
    slow = read.delays(f"{final}/sdf/nom_typ_1p20V_25C/{NAME}__nom_typ_1p20V_25C.sdf")
    width = int(re.search(r"localparam CW = (\d+);", open("src/core.v").read())[1])
    of = {end: net for net, (ends, _, _) in nets.items() for end in ends if end[0] != "PIN"}
    tops = {pin: net for net, (ends, _, _) in nets.items() for where, pin in ends if where == "PIN"}

    placed = sorted(
        (y, x, name, kind, turn)
        for name, (kind, x, y, turn) in cells.items()
        if kind in logic and not short(kind).startswith(SKIP)
    )
    odd = [k for k in kinds_of(placed) if role(k) == "gate" and not all(isinstance(t, int) for t in logic[k]["out"].values())]
    if odd:
        raise SystemExit(f"no truth table for {', '.join(odd)}, teach read.py about these cells")
    blocks = [(name, *cells[name]) for name in sorted(cells) if cells[name][0] not in logic]
    kinds = kinds_of(placed)

    # nets are numbered by what drives them, cells first, then memories, then pins
    number, starts = {}, []

    def drive(net, box, pin):
        if net:
            number[net] = len(starts)
        starts.append((net, box, pin))

    for y, x, name, kind, turn in placed:
        w = round(sizes[kind]["size"][0] * 1000)
        for pin in logic[kind]["out"]:
            metal = sizes[kind]["pins"][pin]["metal"][0]
            drive(of.get((name, pin)), (x, y, x + w, y + ROW), middle(x, y, sizes[kind]["size"], metal, turn))
    for name, kind, x, y, turn in blocks:
        for pin, about in sizes[kind]["pins"].items():
            if about["way"] == "OUTPUT":
                drive(of.get((name, pin)), None, middle(x, y, sizes[kind]["size"], about["metal"][0], turn))
    for pin, (way, x, y) in sorted(pins.items()):
        if way == "INPUT":
            drive(tops.get(pin), None, (x, y))
    print(len(placed), "cells", len(kinds), "kinds", len(starts), "drivers", len(nets), "nets")
    if os.environ.get("NAMES"):         # a file with a name for each number
        open(os.environ["NAMES"], "w").write("\n".join(net or "none" for net, _, _ in starts))

    moves, steps, begin = bytearray(), [], []
    lost = 0
    for net, box, pin in starts:
        _, lines, vias = nets.get(net, ((), (), ()))
        touch = walk.graph(lines, vias)
        if not touch:
            begin += [0, 0, 0]
            moves.append(walk.END)
            continue
        inside = box and [p for p in touch if p[0] == 1 and box[0] <= p[1] <= box[2] and box[1] <= p[2] <= box[3]]
        start = min(inside or touch, key=lambda p: abs(p[1] - pin[0]) + abs(p[2] - pin[1]))
        begin += [start[0], round(start[1] / walk.X), round(start[2] / walk.Y)]
        seen = walk.walk(touch, start, moves, steps)
        lost += len(touch) - len(seen)
    print(len(moves), "moves", len(steps), "step bytes", lost, "points not reached")

    fills = [k for k in logic if short(k).startswith(SKIP)]
    box, what, node, side, counts = drawn(kinds + fills, sizes, logic, gds)
    print(sum(counts[kinds.index(c[3])][1] for c in placed), "transistors in", len(placed), "cells")
    delay = [min(255, round(slow.get(c[2], 0) / 10)) for c in placed]
    slot = [owner(of.get((c[2], "Q")), width) for c in placed if role(c[3]) == "flop"]
    print("delays in 10 ps", collections.Counter(d // 10 * 10 for d in delay).most_common(12))
    print("flip-flops per thread", sorted(collections.Counter(slot).items()))
    # a letter on its way, how many bits are still missing, and a letter once whole
    letters, missing, whole = register(number, "dr", 16), register(number, "rem", 5), register(number, "hr", 16, width, below("hr"))
    print("bits found per thread", [[sum(n != NONE for n in some) for some in all_] for all_ in zip(letters, missing, whole)])

    pack = Stream()
    pack.add("kind", "B", [kinds.index(c[3]) for c in placed])
    pack.add("row", "B", [(c[0] - die[1]) // ROW for c in placed])
    pack.add("site", "H", [b if a[0] != c[0] else b - (a[1] - die[0]) // SITE
                           for a, c, b in zip([(None, 0)] + placed, placed, [(c[1] - die[0]) // SITE for c in placed])])
    pack.add("turn", "B", [("N", "FN", "FS", "S").index(c[4]) for c in placed])
    pack.add("delay", "B", delay)
    pack.add("slot", "B", slot)
    pack.add("box", "H", box)
    pack.add("what", "B", what)
    pack.add("node", "B", node)
    pack.add("side", "B", side)
    pack.add("in", "H", [number.get(of.get((c[2], pin)), NONE) for c in placed for pin in logic[c[3]]["in"]])
    pack.add("layer", "B", begin[0::3])
    pack.add("x", "H", begin[1::3])
    pack.add("y", "H", begin[2::3])
    pack.add("move", "B", moves)
    pack.add("step", "B", steps)
    pack.save(out, {
        "die": die,
        "kinds": [[short(k), round(sizes[k]["size"][0] * 1000 / SITE), *n, role(k), len(logic[k]["in"]),
                   *[f"{t:x}" if isinstance(t, int) else "" for t in logic[k]["out"].values()]]
                  for k, n in zip(kinds + fills, counts)],
        "stripes": read.stripes(f"{final}/def/{NAME}.def"),
        "ports": {p: at[1:] for p, at in pins.items() if p not in ("VPWR", "VGND")},
        "blocks": [{"name": n, "kind": k, "x": x, "y": y, "turn": t, "size": sizes[k]["size"], "delay": round(slow.get(n, 0) / 10),
                    "pins": buses((p, number.get(of.get((n, p)), NONE)) for p in sizes[k]["pins"] if p.startswith("A_") and "BIST" not in p)}
                   for n, k, x, y, t in blocks],
        "pins": buses((p, number.get(net, NONE)) for p, net in tops.items()),
        "letters": letters,
        "missing": missing,
        "whole": whole,
    })


main(*sys.argv[1:])
