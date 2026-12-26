"""packs a finished layout for our page, every gate, every wire and what each gate computes

usage pack.py RUN CELLS.lef CELLS.lib OUT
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


def corner(cell, size, point, turn):
    """where a point of a cell lies once that cell is placed and turned"""
    w, h = size
    x, y = point
    if turn in ("S", "FN"):
        x = w - x
    if turn in ("S", "FS"):
        y = h - y
    return cell[0] + round(x * 1000), cell[1] + round(y * 1000)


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


def main(made, lef, lib, out):
    sizes, logic = read.lef(lef), read.liberty(lib)
    die, cells, nets = read.layout(f"{made}/runs/wokwi/final/def/{NAME}.def")
    of = {end: net for net, (ends, _, _) in nets.items() for end in ends if end[0] != "PIN"}
    tops = {pin: net for net, (ends, _, _) in nets.items() for where, pin in ends if where == "PIN"}

    placed = sorted(
        (y, x, name, kind, turn)
        for name, (kind, x, y, turn) in cells.items()
        if kind in logic and not short(kind).startswith(SKIP)
    )
    blocks = [(name, *cells[name]) for name in sorted(cells) if cells[name][0] not in logic]
    kinds = [k for k, _ in collections.Counter(c[3] for c in placed).most_common()]

    # nets are numbered by what drives them, cells first, then memories, then pins
    number, starts = {}, []

    def drive(net, box, pin):
        if net and net not in number:
            number[net] = len(starts)
            starts.append((net, box, pin))

    for y, x, name, kind, turn in placed:
        for pin in logic[kind]["out"]:
            metal = sizes[kind]["pins"][pin]["metal"]
            _, x0, y0, x1, y1 = metal[0]
            drive(of.get((name, pin)), (x, y, x + round(sizes[kind]["size"][0] * 1000), y + ROW),
                  corner((x, y), sizes[kind]["size"], ((x0 + x1) / 2, (y0 + y1) / 2), turn))
    print(len(placed), "cells", len(kinds), "kinds", len(number), "nets driven by cells of", len(nets))

    moves, steps, begin = bytearray(), [], []
    lost = 0
    for net, box, pin in starts:
        _, lines, vias = nets[net]
        touch = walk.graph(lines, vias)
        if not touch:
            begin += [0, 0, 0]
            moves.append(walk.END)
            continue
        inside = [p for p in touch if p[0] == 1 and box[0] <= p[1] <= box[2] and box[1] <= p[2] <= box[3]]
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
        "blocks": [[n, k, x, y, t] for n, k, x, y, t in blocks],
        "pins": sorted(tops),
    })


main(*sys.argv[1:])
