"""packs a finished layout for our page, every gate, every wire and what each gate computes

usage pack.py RUN CELLS.lib OUT CELLS.lef MEMORY.lef...
"""

import collections
import gzip
import json
import struct
import sys

import read
import walk

NAME = "tt_um_hhs_asic2027"
SITE, ROW = 480, 3780  # nanometres
NONE = 0xFFFF
SKIP = ("fill", "decap")


def short(kind):
    return kind.replace("sg13cmos5l_", "")


def role(kind):
    for name in ("dfrb", "lgcp", "tie", "antenna"):
        if short(kind).startswith(name):
            return {"dfrb": "flop", "lgcp": "clock gate"}.get(name, name)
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


def main(made, lib, out, *lefs):
    sizes, logic = {}, read.liberty(lib)
    for path in lefs:
        sizes |= read.lef(path)
    die, cells, nets, pins = read.layout(f"{made}/runs/wokwi/final/def/{NAME}.def")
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

    pack = Stream()
    pack.add("kind", "B", [kinds.index(c[3]) for c in placed])
    pack.add("row", "B", [(c[0] - die[1]) // ROW for c in placed])
    pack.add("site", "H", [b if a[0] != c[0] else b - (a[1] - die[0]) // SITE
                           for a, c, b in zip([(None, 0)] + placed, placed, [(c[1] - die[0]) // SITE for c in placed])])
    pack.add("turn", "B", [("N", "FN", "FS", "S").index(c[4]) for c in placed])
    pack.add("in", "H", [number.get(of.get((c[2], pin)), NONE) for c in placed for pin in logic[c[3]]["in"]])
    pack.add("layer", "B", begin[0::3])
    pack.add("x", "H", begin[1::3])
    pack.add("y", "H", begin[2::3])
    pack.add("move", "B", moves)
    pack.add("step", "B", steps)
    pack.save(out, {
        "die": die,
        "kinds": [[short(k), round(sizes[k]["size"][0] * 1000 / SITE), role(k), len(logic[k]["in"]),
                   *[f"{t:x}" if isinstance(t, int) else "" for t in logic[k]["out"].values()]] for k in kinds],
        "blocks": [{"name": n, "kind": k, "x": x, "y": y, "turn": t, "size": sizes[k]["size"],
                    "pins": buses((p, number.get(of.get((n, p)), NONE)) for p in sizes[k]["pins"] if p.startswith("A_") and "BIST" not in p)}
                   for n, k, x, y, t in blocks],
        "pins": buses((p, number.get(net, NONE)) for p, net in tops.items()),
    })


main(*sys.argv[1:])
