# SPDX-License-Identifier: Apache-2.0
"""turns a finished bitstream back into a circuit, so our checks run on what a board really gets

usage readback.py database part board.bit board.xdc pads.h out.v

every bit is looked up in prjxray's database, wires are followed from tile to tile, and a simulator gets
tables, flip-flops and memories exactly as these bits set them, with no help from a netlist or a placer
"""

import csv
import functools
import json
import os
import re
import struct
import sys

WIDE = 96           # ports pad_in, pad_out and pad_t, same as in pads.py
WORDS = 101         # of a frame
FOUR = "ABCD"
MODELS = {"SLICEL": "slice", "SLICEM": "slice", "ILOGICE3": "input", "OLOGICE3": "output", "PLLE2_ADV": "pll",
          "IOB33": "pad", "IOB33S": "pad", "IOB33M": "pad"}


class Fault(Exception):
    """these bits do not make a circuit this script knows"""


def need(ok, *words):
    if not ok:
        raise Fault(" ".join(str(w) for w in words))


# ---------------------------------------------------------------- bits of a file

def frames(path, part):
    """words of each frame, by address, in same order a chip takes them"""
    order = []
    for half, rows in part["global_clock_regions"].items():
        for row, r in rows["rows"].items():
            for bus, b in r["configuration_buses"].items():
                kind = {"CLB_IO_CLK": 0, "BLOCK_RAM": 1}[bus]
                for column, c in b["configuration_columns"].items():
                    base = kind << 23 | (half == "bottom") << 22 | int(row) << 17 | int(column) << 7
                    order += [base + minor for minor in range(c["frame_count"])]
    order.sort()
    place = {a: i for i, a in enumerate(order)}
    with open(path, "rb") as f:
        data = f.read()
    start = data.index(b"\xaa\x99\x55\x66") + 4
    count = (len(data) - start) // 4
    words = struct.unpack_from(f">{count}I", data, start)
    out, at, reg, far = {}, 0, 0, 0
    while at < count:
        w = words[at]
        at += 1
        if w >> 29 == 1:
            reg, n = w >> 13 & 31, w & 0x7FF
        elif w >> 29 == 2:
            n = w & 0x7FFFFFF
        else:
            continue
        if w >> 27 & 3 != 2 or not n:
            continue
        body = words[at:at + n]
        at += n
        if reg == 1:
            far = body[0]
        elif reg == 12:
            need(body[0] == part["idcode"], "bitstream is for id", hex(body[0]))
        elif reg == 2:
            i, j = place[far], 0
            while j < n and i < len(order):
                out[order[i]] = body[j:j + WORDS]
                j += WORDS
                if i + 1 < len(order) and order[i + 1] >> 17 != order[i] >> 17:
                    j += 2 * WORDS      # two empty frames end each row
                i += 1
    need(len(out) == len(order), f"{len(out)} of {len(order)} frames")
    return out


class Database:
    def __init__(self, root, part):
        self.root = root
        with open(self.path(part, "part.json")) as f:
            self.part = json.load(f)
        with open(self.path(part, "package_pins.csv")) as f:
            self.pins = {r["pin"]: r["site"] for r in csv.DictReader(f)}
        fabric = re.match(r"xc7a\d+t", part)[0].replace("xc7a35t", "xc7a50t")
        with open(self.path(fabric, "tilegrid.json")) as f:
            self.grid = json.load(f)
        with open(self.path(fabric, "tileconn.json")) as f:
            joins = json.load(f)
        self.at = {(t["grid_x"], t["grid_y"]): name for name, t in self.grid.items()}
        self.site_of, self.name_of = {}, {}         # a site by its tile and place there, and back
        for tile, t in self.grid.items():
            spots = [(s, *re.fullmatch(r"(\w+)_X(\d+)Y(\d+)", s).groups()) for s in t["sites"]]
            for s, prefix, x, y in spots:
                x0, y0 = (min(int(o[i]) for o in spots if o[1] == prefix) for i in (2, 3))
                key = f"{prefix}_X{int(x) - x0}Y{int(y) - y0}"
                self.site_of[tile, key], self.name_of[s] = s, (tile, key)
        self.joins = {}
        for e in joins:
            (dx, dy), (a, b) = e["grid_deltas"], e["tile_types"]
            for wa, wb in e["wire_pairs"]:
                self.joins.setdefault((a, wa), []).append((dx, dy, b, wb))
                self.joins.setdefault((b, wb), []).append((-dx, -dy, a, wa))

    def path(self, *names):
        return os.path.join(self.root, *names)

    def lines(self, name):
        path = self.path(name)
        if os.path.exists(path):
            with open(path) as f:
                yield from (t.split() for t in f if t.strip())

    @functools.lru_cache(None)
    def bits(self, kind, bus):
        """features of a tile type by a bit each one has set, and those which only have cleared bits"""
        out, zero = {}, []
        name = f"segbits_{kind.lower()}{'.block_ram' if bus == 'BLOCK_RAM' else ''}.db"
        for feature, *bits in self.lines(name):
            spot = [(int(b.lstrip("!").split("_")[0]), int(b.split("_")[1])) for b in bits]
            ones, low = ([s for s, b in zip(spot, bits) if (b[0] == "!") == no] for no in (False, True))
            (out.setdefault(ones[0], []) if ones else zero).append((feature.split(".", 1)[1], ones, low))
        return out, zero

    @functools.lru_cache(None)
    def kind(self, name):
        """pips, sites, pins which drive a wire, fixed connections and types of sites of a tile type"""
        with open(self.path(f"tile_type_{name}.json")) as f:
            t = json.load(f)
        pips = set()
        for p in t["pips"].values():
            pips.add((p["dst_wire"], p["src_wire"]))
            if p["is_directional"] == "0":
                pips.add((p["src_wire"], p["dst_wire"]))
        sites, pins, types = {}, {}, {}
        for s in t["sites"]:
            key = f"{s['prefix']}_{s['name']}"
            types[key] = s["type"]
            sites[key] = {p: v if isinstance(v, str) else v["wire"] for p, v in s["site_pins"].items() if v}
            for p, w in sites[key].items():
                if self.site(s["type"])[p]["direction"] != "IN":
                    pins.setdefault(w, []).append((key, s["type"], p))
        always, default = {}, {}
        for feature, what in self.lines(f"ppips_{name.lower()}.db"):
            _, dst, src = feature.split(".")
            if what == "always":
                always.setdefault(dst, []).append(src)
            elif what == "default":
                default[dst] = src
        return pips, sites, pins, always, default, types

    @functools.lru_cache(None)
    def site(self, name):
        with open(self.path(f"site_type_{name}.json")) as f:
            return json.load(f)["site_pins"]
