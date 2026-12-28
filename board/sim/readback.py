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


# ---------------------------------------------------------------- wires

class Fabric:
    """active features of each tile, and a way back from any wire to its driver"""

    def __init__(self, db, words):
        self.db, self.on, self.pips, self.nodes, self.names, self.known = db, {}, {}, {}, [], {}
        strange = 0
        for tile, t in db.grid.items():
            for bus, b in t["bits"].items():
                alias = b.get("alias")
                kind, skip = (alias["type"], alias["start_offset"]) if alias else (t["type"], 0)
                base, ones = int(b["baseaddr"], 16), set()
                for f in range(b["frames"]):
                    frame = words[base + f]
                    for i in range(b["words"]):
                        w = frame[b["offset"] + i]
                        if b["offset"] + i == 50:
                            w &= ~0x1FFF        # a checksum of this frame
                        while w:
                            low = w & -w
                            ones.add((f, 32 * (i + skip) + low.bit_length() - 1))
                            w ^= low
                (table, zero), left = db.bits(kind, bus), set(ones)
                got = self.on.setdefault(tile, set())
                got.update(feature for feature, _, low in zero if ones.isdisjoint(low))
                for one in ones:
                    for feature, high, low in table.get(one, ()):
                        if ones.issuperset(high) and ones.isdisjoint(low):
                            got.add(feature)
                            left.difference_update(high)
                strange += len(left)
                if left and strange < 200:
                    print("no feature explains", tile, bus, sorted(left)[:8])
        self.strange = strange
        for tile, got in self.on.items():
            pips = db.kind(db.grid[tile]["type"])[0]
            for feature in got:
                two = tuple(feature.split("."))
                if two in pips:
                    self.pips.setdefault((tile, two[0]), []).append(two[1])

    def node(self, tile, wire):
        """number of a metal wire, which may cross many tiles"""
        if (tile, wire) not in self.nodes:
            n = len(self.names)
            self.nodes[tile, wire] = n
            self.names.append([(tile, wire)])
            for t, w in self.names[n]:
                g = self.db.grid[t]
                for dx, dy, kind, other in self.db.joins.get((g["type"], w), ()):
                    near = self.db.at.get((g["grid_x"] + dx, g["grid_y"] + dy))
                    if near and self.db.grid[near]["type"] == kind and (near, other) not in self.nodes:
                        self.nodes[near, other] = n
                        self.names[n].append((near, other))
        return self.nodes[tile, wire]

    def source(self, tile, wire, seen=()):
        """what drives a wire, 0 or 1 or a pin of a site as tile, site, type and pin, else None"""
        n = self.node(tile, wire)
        if n in self.known:
            return self.known[n]
        need(n not in seen, "a loop of wires at", tile, wire)
        seen, found, rest = (*seen, n), set(), None
        for t, w in self.names[n]:
            _, _, pins, always, default, _ = self.db.kind(self.db.grid[t]["type"])
            for key, kind, pin in pins.get(w, ()):
                found.add(int(pin == "HARD1") if kind == "TIEOFF" else (t, key, kind, pin))
            for src in (*self.pips.get((t, w), ()), *always.get(w, ())):
                got = self.source(t, src, seen)
                if got is not None:
                    found.add(got)
            if w in default:
                rest = int(default[w] == "VCC_WIRE")
        found = {memory_pin(f) for f in found}
        need(len(found) < 2, "two drivers", tile, wire, found)
        self.known[n] = found.pop() if found else rest
        return self.known[n]


def memory_pin(f):
    """a block memory has its pins twice, as one of 36 and as two of 18 kbit"""
    if isinstance(f, int) or not f[1].startswith("RAMB"):
        return f
    tile, key, kind, pin = f
    name, bit = re.fullmatch(r"(DO[AB]DO|DOP[AB]DOP|DO|DOP|\w+?)(\d*)", pin).groups()
    bit = int(bit or 0)
    if kind == "FIFO18E1" and name in ("DO", "DOP"):
        wide = 16 if name == "DO" else 2
        name, bit = name + "AB"[bit // wide] + name, bit % wide
    if kind == "RAMBFIFO36E1" and re.fullmatch("DOP?[AB]DOP?", name):
        return tile, bit % 2, name, bit // 2
    return tile, int(kind == "RAMB18E1"), name, bit
