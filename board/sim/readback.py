# SPDX-License-Identifier: Apache-2.0
"""turns a finished bitstream back into a circuit, so our checks run on what a board really gets

usage readback.py database part board.bit board.xdc pads.h out.v top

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
          "IOB33": "pad", "IOB33S": "pad", "IOB33M": "pad", "BUFHCE": "buffer"}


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
            if what == "always" and dst not in pins:        # else this is a way through a site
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
        seen, clear = {}, set()     # tile of each set bit, and set bits with a meaning, since tiles may overlap
        for tile, t in db.grid.items():
            for bus, b in t["bits"].items():
                alias = b.get("alias")
                kind, skip = (alias["type"], alias["start_offset"]) if alias else (t["type"], 0)
                base, ones, first = int(b["baseaddr"], 16), set(), 32 * (b["offset"] - skip)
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
                table, zero = db.bits(kind, bus)
                got = self.on.setdefault(tile, set())
                got.update(feature for feature, _, low in zero if ones.isdisjoint(low))
                for one in ones:
                    seen[base + one[0], first + one[1]] = tile
                    for feature, high, low in table.get(one, ()):
                        if ones.issuperset(high) and ones.isdisjoint(low):
                            got.add(feature)
                            clear.update((base + f, first + b) for f, b in high)
        strange = sorted(seen.keys() - clear)
        print(len(seen), "bits are set,", len(strange), "of these have no known meaning")
        for frame, spot in strange[:40]:
            print("unknown bit", hex(frame), spot, seen[frame, spot])
        self.strange = len(strange)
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
    if isinstance(f, int) or isinstance(f[1], int) or not f[1].startswith("RAMB"):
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


# ---------------------------------------------------------------- circuit

def other(value):
    """an inverted expression"""
    return {"1'b0": "1'b1", "1'b1": "1'b0"}.get(value, f"~{value}")


def lean(bits, inputs):
    """a lookup table without its fixed inputs, and then without those which change nothing"""
    for fixed in (True, False):
        for i in reversed(range(len(inputs))):
            lo, hi = (sum((bits >> a & 1) << k for k, a in enumerate(a for a in range(1 << len(inputs)) if a >> i & 1 == v))
                      for v in (0, 1))
            if isinstance(inputs[i], int) if fixed else lo == hi:
                bits = hi if fixed and inputs[i] else lo
                inputs = inputs[:i] + inputs[i + 1:]
    return bits, inputs


def table(bits, inputs):
    """a lookup table as an expression"""
    if not inputs:
        return f"1'b{bits}"
    if len(inputs) == 1 and bits == 2:
        return inputs[0]
    return f"{1 << len(inputs)}'h{bits:x} >> {{{', '.join(reversed(inputs))}}}"


class Circuit:
    """verilog of every cell which a pad, a memory or a flip-flop needs"""

    def __init__(self, fabric, pads, ports):
        self.f, self.db, self.pads, self.ports = fabric, fabric.db, pads, ports
        self.text, self.late, self.flops, self.wires, self.made = [], [], {}, {}, {}
        self.halves, self.todo, self.used, self.gives, self.faults = [], [], set(), {}, []
        self.second = set()         # tiles which make a clock for a second copy of our chip
        self.count = dict.fromkeys(("tables", "carry bits", "flip-flops", "half memories"), 0)

    def tried(self, work, *args):
        """a result, or 0 and a noted fault, so one run shows every fault"""
        try:
            return work(*args)
        except (Fault, KeyError, AttributeError, TypeError, ValueError) as e:
            self.faults.append(str(e) if isinstance(e, Fault) else f"{type(e).__name__} {e} in {work.__name__} {args}")
            return "1'b0"

    # ---- names
    def pin(self, tile, key, name):
        """what drives an input pin of a site"""
        return self.f.source(tile, self.db.kind(self.db.grid[tile]["type"])[1][key][name])

    def net(self, src):
        """an expression for a driver, and its cell if this is new"""
        need(src is not None, "nothing drives a wire")
        if isinstance(src, int):
            return f"1'b{src}"
        if src not in self.wires:
            tile, key, kind, pin = src
            if isinstance(key, int):
                self.wires[src] = self.memory(*src)
            else:
                need(kind in MODELS, "no model for", *src)
                self.wires[src] = self.tried(getattr(self, MODELS[kind]), tile, key, pin)
        return self.wires[src]

    def at(self, tile, key, name):
        src = self.pin(tile, key, name)
        need(src is not None, "nothing drives", tile, key, name)
        return self.net(src)

    def assign(self, name, value):
        self.text.append(f"  wire {name} = {value};")
        return name

    # ---- slices
    @functools.lru_cache(None)
    def settings(self, tile, key):
        head = f"{self.db.kind(self.db.grid[tile]['type'])[5][key]}_{key.split('_')[1][:2]}."
        return {f[len(head):] for f in self.f.on.get(tile, ()) if f.startswith(head)}

    def inside(self, tile, key, what):
        """a wire inside a slice, such as O6A, O5B, F7A, F8, C0 to C4, X0 to X3, QA and Q5A"""
        spot = tile, key, what
        if spot not in self.made:
            self.made[spot] = None
            self.made[spot] = self.tried(self.new, tile, key, what)
        need(self.made[spot], "a loop of logic at", *spot)
        return self.made[spot]

    def new(self, tile, key, what):
        on = self.settings(tile, key)
        name = f"{tile}_{key.split('_')[1][:2]}_{what}"
        if what[:2] in ("O5", "O6"):
            letter = what[2]
            need(not on & {f"{letter}LUT.RAM", f"{letter}LUT.SRL"}, "a table used as memory", name)
            head = f"{letter}LUT.INIT["
            bits = sum(1 << int(f[len(head):-1]) for f in on if f.startswith(head))
            wide = int(what[1])
            self.count["tables"] += 1
            # two tables share their inputs, so a wire may seem to lead back through one which has no use for it
            bits, used = lean(bits & ((1 << (1 << wide)) - 1),
                              [self.pin(tile, key, f"{letter}{i}") for i in range(1, wide + 1)])
            return self.assign(name, table(bits, [self.net(src) for src in used]))

        def see(other):
            return self.inside(tile, key, other)
        if what in ("F7A", "F7B", "F8"):
            a, b, sel = {"F7A": ("O6A", "O6B", "AX"), "F7B": ("O6C", "O6D", "CX"), "F8": ("F7A", "F7B", "BX")}[what]
            return self.assign(name, f"{self.at(tile, key, sel)} ? {see(a)} : {see(b)}")
        if what[0] in "CX":
            i = int(what[1])
            if what == "C0":
                if "PRECYINIT.CIN" in on:
                    return self.at(tile, key, "CIN")
                return self.at(tile, key, "AX") if "PRECYINIT.AX" in on else f"1'b{int('PRECYINIT.C1' in on)}"
            if what[0] == "X":
                return self.assign(name, f"{see('O6' + FOUR[i])} ^ {see(f'C{i}')}")
            self.count["carry bits"] += 1
            letter = FOUR[i - 1]
            other = see("O5" + letter) if f"CARRY4.{letter}CY0" in on else self.at(tile, key, letter + "X")
            return self.assign(name, f"{see('O6' + letter)} ? {see(f'C{i - 1}')} : {other}")
        if what[0] == "Q":
            letter = what[-1]
            half = f"{letter}5FF" if what[1] == "5" else f"{letter}FF"
            self.count["flip-flops"] += 1
            self.todo.append((tile, key, what, name, half))     # its inputs come later, since these may lead back here
            self.text.append(f"  reg {name} = 1'b{int(f'{half}.ZINI' not in on)};")
            return name
        raise Fault("no wire", what)

    def mux(self, tile, key, head, pick):
        got = [f[len(head) + 1:] for f in self.settings(tile, key) if f.startswith(head + ".")]
        need(len(got) == 1, tile, key, head, "is set to", got)
        return self.choice(tile, key, got[0], pick)

    def choice(self, tile, key, what, letter):
        i = FOUR.index(letter)
        if what == letter + "X":
            return self.at(tile, key, what)
        return self.inside(tile, key, {"O5": "O5" + letter, "O6": "O6" + letter, "XOR": f"X{i}", "CY": f"C{i + 1}",
                                       "F7": "F7A" if i < 2 else "F7B", "F8": "F8", letter + "5Q": "Q5" + letter}[what])

    def slice(self, tile, key, pin):
        if pin in FOUR:
            return self.inside(tile, key, "O6" + pin)
        if pin == "COUT":
            return self.inside(tile, key, "C4")
        if pin[1:] == "MUX":
            return self.mux(tile, key, f"{pin[0]}OUTMUX", pin[0])
        need(pin[1:] == "Q", "no slice pin", pin)
        return self.inside(tile, key, "Q" + pin[0])

    def flop(self, tile, key, what, name, half):
        on, letter = self.settings(tile, key), what[-1]
        need("LATCH" not in on, "a latch at", name)
        if what[1] == "5":
            one, two = f"{letter}5FFMUX.IN_A" in on, f"{letter}5FFMUX.IN_B" in on
            need(one != two, name, "has no input")
            d = self.inside(tile, key, "O5" + letter) if one else self.at(tile, key, letter + "X")
        else:
            d = self.mux(tile, key, f"{letter}FFMUX", letter)
        clock = self.clock(self.pin(tile, key, "CLK")), "neg" if "CLKINV" in on else "pos"
        enable = self.at(tile, key, "CE") if "CEUSEDMUX" in on else "1'b1"
        reset = self.at(tile, key, "SR") if "SRUSEDMUX" in on else "1'b0"
        group = (*clock, enable, reset, "FFSYNC" in on)
        self.flops.setdefault(group, []).append((name, int(f"{half}.ZRST" not in on), d))

    # ---- clocks
    def clock(self, src):
        """name of a clock at its root, through each buffer on its way"""
        for _ in range(9):
            need(isinstance(src, tuple), "a clock pin has", src)
            tile, key, kind, pin = src
            if pin in ("CLKOUT0", "CLKOUT1"):
                return "clkb" if tile in self.second else "clk" if pin == "CLKOUT0" else "clk50"
            if kind.startswith("IOB33"):
                return self.ports[tile, key]
            if kind in ("BUFHCE", "BUFGCTRL"):
                need(f"{kind}.{key}.IN_USE" in self.f.on.get(tile, ()), key, "is off")
            need(kind in ("BUFHCE", "BUFGCTRL", "ILOGICE3"), "a clock comes from", *src)
            src = self.pin(tile, key, {"BUFHCE": "I", "BUFGCTRL": "I0", "ILOGICE3": "D"}[kind])
        raise Fault("a clock has no root")

    def pll(self, tile, key, pin):
        need(pin == "LOCKED", "logic uses pll pin", pin)
        return "locked"

    def buffer(self, tile, key, pin):
        """a clock buffer which passes data on"""
        need(f"BUFHCE.{key}.IN_USE" in self.f.on.get(tile, ()), key, "is off")
        return self.at(tile, key, "I")

    # ---- pads
    def side(self, tile, key):
        """what this half of a pad's tile is set to, a lower one has odd numbers and is called Y1"""
        head = f"{key.split('_')[0]}_Y{int(self.db.site_of[tile, key][-1]) % 2}."
        return {f[len(head):] for f in self.f.on.get(tile, ()) if f.startswith(head)}

    def input(self, tile, key, pin):
        need(pin == "O", "no input register is known", tile, key, pin)
        on, d = self.side(tile, key), self.at(tile, key, "D")
        need("IDELMUXE3.P1" in on, "an input goes through a delay at", tile, key)
        return d if "ZINV_D" in on else self.assign(f"{tile}_{key}_O", other(d))

    def output(self, tile, key, pin):
        on = self.side(tile, key)
        if pin == "OQ":
            need({"OMUX.D1", "OQUSED"} <= on, tile, key, "gives no data", *on)
            d, turn = self.at(tile, key, "D1"), "IS_D1_INVERTED" in on
        else:
            need(pin == "TQ" and "OSERDES.DATA_RATE_TQ.BUF" in on, tile, key, pin, "is unknown", *on)
            d, turn = self.at(tile, key, "T1"), "ZINV_T1" not in on
        return self.assign(f"{tile}_{key}_{pin}", other(d)) if turn else d

    def pad(self, tile, key, pin):
        need(pin == "I", "no pad pin", pin)
        return f"pad_in[{self.pads[tile, key]}]"

    # ---- block memories, each half by itself
    def memory(self, tile, half, name, bit):
        """an output bit of one half"""
        if (tile, half) not in self.halves:
            self.halves.append((tile, half))
            self.count["half memories"] += 1
            self.text += [f"  wire [15:0] {tile}_{half}_doado, {tile}_{half}_dobdo;",
                          f"  wire [1:0] {tile}_{half}_dopadop, {tile}_{half}_dopbdop;"]
        self.used.add((tile, half, name, bit))
        return f"{tile}_{half}_{name.lower()}[{bit}]"

    def half(self, tile, half):
        head, lu, base = f"RAMB18_Y{half}.", "LU"[half], f"{tile}_{half}"
        on = {f[len(head):] for f in self.f.on.get(tile, ()) if f.startswith(head)}
        whole = {f for f in self.f.on.get(tile, ()) if f.startswith("RAMB36.")}
        need("IN_USE" in on, base, "is off")
        need(not any(f.startswith(("INIT", "DOA_REG", "DOB_REG", "FIFO")) for f in on), base, "has", on)
        need(not any("ECC" in f or "_LOWER" in f for f in whole), base, "has", whole)
        need(sum(f.startswith("ZSRVAL") for f in on) == 36, base, "resets to other words than 0")

        def wire(name):
            return self.f.source(tile, f"BRAM_FIFO36_{name}")

        def bit(name, i):
            src = wire(f"{name}{lu}{i}")
            return "1'b1" if src is None else self.net(src)

        def bus(name, bits):
            return "{" + ", ".join(bit(name, i) for i in reversed(bits)) + "}"

        def one(name, pin=None):
            src = wire(pin or name + lu)
            need(src is not None, "nothing drives", name, "of", base)
            return self.net(src) if f"ZINV_{name}" in on else other(self.net(src))

        def width(what):
            sdp = {"READ_WIDTH_A": "SDP_READ_WIDTH_36", "WRITE_WIDTH_B": "SDP_WRITE_WIDTH_36"}.get(what)
            if sdp in on:
                return 36
            got = [int(f.rsplit("_", 1)[1]) for f in on if f.startswith(what)]
            need(got in ([1], [4], [9], [18]), base, what, got)
            return got[0] if got[0] > 1 else 0      # an unused port looks like one of width 1

        def mode(port):
            got = [f[13:] for f in on if f.startswith(f"WRITE_MODE_{port}_")]
            return got[0] if got else "WRITE_FIRST"

        clocks = []
        for name in ("CLKARDCLK", "CLKBWRCLK"):
            src = wire(name + lu)
            text = "1'b0" if src in (None, 0, 1) else self.clock(src)
            clocks.append(text if f"ZINV_{name}" in on or text == "1'b0" else other(text))
        w = {k: width(k) for k in ("READ_WIDTH_A", "READ_WIDTH_B", "WRITE_WIDTH_A", "WRITE_WIDTH_B")}
        for port, other_port in (("READ_WIDTH_A", "READ_WIDTH_B"), ("WRITE_WIDTH_B", "WRITE_WIDTH_A")):
            if w[port] == 36:           # one port has wires of both, which only shows as a width of 18 there
                need(w[other_port] == 18, base, "has half a word", w)
                w[other_port] = 0
        odd = {k for k in w if f"RAMB36.BRAM36_{k}_1" in whole}
        need(not odd or all(w[k] == 4 * (k in odd) for k in w), base, "has a ninth bit beside", w, whole)
        for p in "AB":
            need(0 in (w[f"READ_WIDTH_{p}"], w[f"WRITE_WIDTH_{p}"]) or w[f"READ_WIDTH_{p}"] == w[f"WRITE_WIDTH_{p}"],
                 base, "has two widths on one port", w)
        print("memory", base, w, mode("A"), mode("B"), "with a ninth bit in half 0" if odd else "")
        for p, wide in (("A", w["READ_WIDTH_A"]), ("B", w["READ_WIDTH_B"] or w["READ_WIDTH_A"] // 36 * 18)):
            self.gives[tile, half, f"DO{p}DO"] = 4 if wide == 4 else min(wide // 9 * 8, 16)
            self.gives[tile, half, f"DOP{p}DOP"] = int(half == 0 and wide > 0) if odd else min(wide // 9, 2)
        for p, clock, enable, name in (("A", clocks[0], "ENARDEN", "WEA"), ("B", clocks[1], "ENBWREN", "WEBWE")):
            write = [bit(name, i) for i in range(4)]
            need(w[f"WRITE_WIDTH_{p}"] or w["WRITE_WIDTH_B"] == 36 or "1'b0" in (clock, one(enable)) or
                 write == ["1'b0"] * 4, base, "may write by its unused port", p, clock, one(enable), *write)
            need(not odd or len(set(write)) == 1, base, "writes parts of 9 bits", *write)
        params = ", ".join([f".{k}({v})" for k, v in w.items()] +
                           [f'.MODE_{p}("{mode(p)}")' for p in "AB"] +
                           [f".HALF({half})", f".ODD({int(bool(odd) and half == 0)})"])
        ports = dict(
            clk_a=clocks[0], clk_b=clocks[1], en_a=one("ENARDEN"), en_b=one("ENBWREN"),
            rst_a=one("RSTRAMARSTRAM", "RSTRAMARSTRAMLRST" if half == 0 else "RSTRAMARSTRAMU"), rst_b=one("RSTRAMB"),
            a=bus("ADDRARDADDR", range(1, 15)), b=bus("ADDRBWRADDR", range(1, 15)), we_a=bus("WEA", range(4)),
            we_b=bus("WEBWE", range(8)), di_a=bus("DIADI", range(16)), di_b=bus("DIBDI", range(16)),
            dip_a=bus("DIPADIP", range(2)), dip_b=bus("DIPBDIP", range(2)), do_a=f"{base}_doado",
            do_b=f"{base}_dobdo", dop_a=f"{base}_dopadop", dop_b=f"{base}_dopbdop")
        self.late.append(f"  half #({params}) {base} ({', '.join(f'.{k}({v})' for k, v in ports.items())});")

    # ---- everything
    def build(self, top, outputs):
        done = set()
        out, off = ["1'b0"] * WIDE, ["1'b1"] * WIDE
        for n, (o, t) in outputs.items():
            out[n], off[n] = (self.tried(self.at, *x) for x in (o, t))
        while self.todo or len(done) < len(self.halves):
            while self.todo:
                self.tried(self.flop, *self.todo.pop())
            for h in [h for h in self.halves if h not in done]:
                done.add(h)
                self.tried(self.half, *h)
        for tile, half, name, bit in sorted(self.used):
            if bit >= self.gives.get((tile, half, name), 16):       # none are known where a fault came first
                self.faults.append(f"{name}{bit} of {tile} {half} is no part of its words")
        lines = ["`default_nettype none", f"module {top} (", f"  input wire clk, clk50, locked,{' clkb,' * bool(self.second)}",
                 f"  input wire [{WIDE - 1}:0] pad_in, output wire [{WIDE - 1}:0] pad_out, pad_t);", *self.text]
        for (clock, edge, enable, reset, sync), flops in self.flops.items():
            when = f"{edge}edge {clock}" + ("" if sync or reset == "1'b0" else f" or posedge {reset}")
            lines.append(f"  always @({when})")
            if reset != "1'b0":
                lines += [f"    if ({reset}) begin", *[f"      {n} <= 1'b{r};" for n, r, _ in flops], "    end else"]
            lines += [f"    if ({enable}) begin", *[f"      {n} <= {d};" for n, _, d in flops], "    end"]
        lines += [*self.late, f"  assign pad_out = {{{', '.join(reversed(out))}}};",
                  f"  assign pad_t = {{{', '.join(reversed(off))}}};", "endmodule", ""]
        return "\n".join(lines)


# ---------------------------------------------------------------- pads and clock maker

def pin_list(path):
    """settings of each port of an xdc file, and ns of each clock"""
    out, periods = {}, {}
    with open(path) as f:
        for line in f:
            m = re.match(r"set_property -dict \{ (.*?) \} \[get_ports \{ (\S+) \}\]", line)
            if m:
                words = m[1].split()
                out[m[2]] = dict(zip(words[::2], words[1::2]))
            m = re.match(r"create_clock -period (\S+) \[get_ports \{ (\S+) \}\]", line)
            if m:
                periods[m[2]] = float(m[1])
    return out, periods


def divide(on, name):
    """a counter of a pll"""
    one, two = ("DIVCLK", "DIVCLK") if name == "DIVCLK" else ("CLKOUT1", "CLKOUT2")

    def number(what):
        head = f"PLLE2_ADV.{name}_{what}["
        return sum(1 << int(f[len(head):-1]) for f in on if f.startswith(head))
    if f"PLLE2_ADV.{name}_{two}_NO_COUNT" in on or f"PLLE2_ADV.{name}_{two}_NO_COUNT[0]" in on:
        return 1
    return (number(f"{one}_HIGH_TIME") or 64) + (number(f"{one}_LOW_TIME") or 64)


def main():
    root, part, bit, xdc, header, target, top = sys.argv[1:]
    db = Database(root, part)
    fabric = Fabric(db, frames(bit, db.part))
    print(sum(len(v) for v in fabric.pips.values()), "switched wires")
    with open(header) as f:
        number = {name: int(n) for n, name in re.findall(r"// pad (\d+) (\S+)", f.read())}
    ports, periods = pin_list(xdc)
    at = {port: db.name_of[db.pins[want["PACKAGE_PIN"]]] for port, want in ports.items()}
    circuit = Circuit(fabric, {at[p]: n for p, n in number.items() if p in at}, {v: k for k, v in at.items()})
    if fabric.strange:
        circuit.faults.append(f"{fabric.strange} set bits have no known meaning")
    outputs = {}
    for port, want in ports.items():
        got = circuit.side(*at[port])
        print(f"pad {port} {want['PACKAGE_PIN']}", *at[port], *sorted(got))
        pull = "PULLTYPE." + want.get("PULLTYPE", "NONE")
        if port in number and pull not in got:
            circuit.faults.append(f"{port} has no {pull}")
        if port in number and not any("IN_ONLY" in f for f in got):
            outputs[number[port]] = [(*at[port], p) for p in "OT"]
    start = next(t for t, g in db.grid.items() if g["type"] == "CFG_CENTER_MID"), "STARTUP_X0Y0"
    if "STARTUP.USRCCLKO_CONNECTED" not in fabric.on.get(start[0], ()):
        circuit.faults.append("flash clock is not joined")
    outputs[number["flash_clk"]] = [(*start, p) for p in ("USRCCLKO", "USRCCLKTS")]
    makers = {}
    for tile, on in fabric.on.items():
        if "UPPER_T" in tile and any(f.startswith("PLLE2_ADV.") for f in on):
            n = [divide(on, k) for k in ("CLKFBOUT", "DIVCLK", "CLKOUT0", "CLKOUT1")]
            key = next(k for k in db.kind(db.grid[tile]["type"])[1] if k.startswith("PLLE2"))
            port = circuit.tried(lambda: circuit.clock(circuit.pin(tile, key, "CLKIN1")))
            makers[tile] = round(1e6 / periods.get(port, 1e6) * n[0] / n[1] / n[2])
            print(f"clock is {makers[tile]} khz, from {port} by", *n, tile)
    circuit.second.update(sorted(makers, key=makers.get)[:-1])      # a slower one
    sys.setrecursionlimit(100000)       # a carry chain leads through many cells
    text = circuit.build(top, outputs)
    with open(target, "w") as f:
        f.write(text)
    print(", ".join(f"{n} {k}" for k, n in circuit.count.items()), "of our bitstream make this circuit")
    for fault in dict.fromkeys(circuit.faults):
        print("fault,", fault)
    sys.exit(1 if circuit.faults else 0)


if __name__ == "__main__":
    main()
