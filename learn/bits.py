#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""reads and writes frames of a description, as bits in order of time or as levels which last so many clocks"""

CLK = 60e6


class Wrong(Exception):
    """a frame does not suit a description"""


# ---- numbers ----
def times(f, v):
    """how often a field comes"""
    if not f.times:
        return 1
    name, add = f.times
    return add if name is None else v[name][0] + add


def pack(sheet, x, n):
    """n bits of a number as these go out, with parity where a description has some"""
    bits = f"{x:0{n}b}"
    if sheet.low_first:
        bits = bits[::-1]
    if sheet.parity is None:
        return bits
    step = sheet.char or n
    out = ""
    for at in range(0, n, step):
        part = bits[at:at + step]
        out += part + str(part.count("1") + sheet.parity & 1)
    return out


def total(check, words):
    state = check.start()
    for x, n in words:
        state = check.step(state, x, n)
    return check.end(state)


def encode(sheet, fields, v):
    """a frame without lead and stuffed bits, `v` holds a list of numbers for each field"""
    out, words = "", []
    for f in fields:
        for x in v[f.name] if f.name else [total(sheet.check, words)]:
            n = f.bits if f.name else sheet.check.bits
            words.append((x, n))
            out += pack(sheet, x, n)
    return out


class Row:
    """bits as `encode` writes these"""

    def __init__(self, row):
        self.row, self.at = row, 0

    def take(self):
        if self.at == len(self.row):
            raise Wrong("short")
        self.at += 1
        return self.row[self.at - 1]

    def over(self):
        if self.at < len(self.row):
            raise Wrong("long")


def decode(sheet, fields, row, asked=None):
    """numbers of a frame, `asked` are numbers of a request if this is its answer"""
    if isinstance(row, str):
        row = Row(row)
    v, words = {}, []
    for f in fields:
        n = f.bits if f.name else sheet.check.bits
        step = sheet.char or n
        got = []
        for _ in range(times(f, asked or v)):
            bits = ""
            for _ in range(0, n, step):
                part = "".join(row.take() for _ in range(step))
                if sheet.parity is not None and row.take() != str(part.count("1") + sheet.parity & 1):
                    raise Wrong("parity")
                bits += part
            x = int(bits[::-1] if sheet.low_first else bits, 2)
            if not f.name and x != total(sheet.check, words):
                raise Wrong("check")
            got.append(x)
            words.append((x, n))
        if f.name:
            v[f.name] = got
            if f.value is not None and any(x != f.value for x in got):
                raise Wrong("constant")
            if not f.times and not f.low <= got[0] <= f.high:
                raise Wrong("range")
    row.over()
    return v


def place(expr, v):
    """first word of memory an answer reads"""
    out = 0
    for op, t in expr:
        x = v[t[1]][0] if isinstance(t, tuple) else t
        out = out + x if op == "+" else out - x if op == "-" else out ^ x
    return out


def answer(sheet, v, memory):
    """what a device says to these numbers"""
    sent = {f.name: f for f in sheet.send if f.name}
    out = {}
    for f in sheet.reply:
        if not f.name:
            continue
        got = []
        for i in range(times(f, v)):
            x = 0
            for op, t in f.expr:
                if isinstance(t, tuple) and t[0] == "field":
                    y = v[t[1]][i if sent[t[1]].times else 0]
                elif isinstance(t, tuple):
                    wide = f.bits > 16
                    p = place(t[1], v) + i * (1 + wide)
                    y = memory[p & 63] | (memory[p + 1 & 63] << 16 if wide else 0)
                else:
                    y = t
                x = x + y if op == "+" else x - y if op == "-" else x ^ y
            got.append(x & f.mask)
        out[f.name] = got
    return out


def follows(sheet, v, got, memory):
    """raises Wrong unless an answer goes with its request, `memory` keeps words heard so far, each with known bits"""
    sent = {f.name: f for f in sheet.send if f.name}
    for f in sheet.reply:
        if not f.name:
            continue
        first = f.expr[0][1]
        if isinstance(first, tuple) and first[0] == "memory":
            p = place(first[1], v)
            for x in got[f.name]:
                for shift, n in ((0, min(16, f.bits)), (16, f.bits - 16))[:1 + (f.bits > 16)]:
                    mask, y = (1 << n) - 1, x >> shift & (1 << n) - 1
                    have, known = memory.get(p & 63, (0, 0))
                    if (have ^ y) & known & mask:
                        raise Wrong("memory")
                    memory[p & 63] = have & ~mask | y, known | mask
                    p += 1
            continue
        for i, x in enumerate(got[f.name]):
            out = 0
            for op, t in f.expr:
                y = t if not isinstance(t, tuple) else v[t[1]][i if sent[t[1]].times else 0]
                out = out + y if op == "+" else out - y if op == "-" else out ^ y
            if out & f.mask != x:
                raise Wrong("answer")


# ---- levels ----
def unit(sheet):
    """clocks of a shortest level"""
    bit = CLK / sheet.rate
    return bit / 2 if sheet.code in ("manchester", "biphase", "clock") else bit


def shapes(sheet, row):
    """levels of a frame and how many units each lasts, `row` as `encode` writes it"""
    rest, out = int(sheet.rest), []
    if sheet.code == "uart":
        n = sheet.char + (sheet.parity is not None)
        for at in range(0, len(row), n):
            out.append((1 - rest, 1))
            out += [(rest if b == "1" else 1 - rest, 1) for b in row[at:at + n]]
            out.append((rest, sheet.stop))
        return out
    row = stuffed(sheet, row)
    if sheet.code == "pulse":
        if sheet.lead:
            out += [(1 - rest, sheet.lead[0]), (rest, sheet.lead[1])]
        for b in row:
            out += [(1 - rest, sheet.pulse[2 * (b == "1")]), (rest, sheet.pulse[2 * (b == "1") + 1])]
        return out + [(1 - rest, sheet.stop)] * bool(sheet.stop)
    level = rest
    for b in sheet.lead + [int(b) for b in row]:
        if sheet.code == "plain":
            out.append((b, 1))
        elif sheet.code == "flip":
            level ^= b == int(sheet.kind)
            out.append((level, 1))
        elif sheet.code == "manchester":
            first = b ^ (sheet.kind == "rise")
            out += [(first, 1), (1 - first, 1)]
        else:
            out.append((1 - level, 1))
            level = 1 - level if b != int(sheet.kind) else level
            out.append((level, 1))
    return out


def stuffed(sheet, row):
    if not sheet.stuff:
        return row
    most, kind = sheet.stuff
    out, run, last = [], 0, ""
    for b in row:
        run, last = run + 1 if b == last else 1, b
        out.append(b)
        if run == most and (kind == "equal" or (last == "1") == (kind == "ones")):
            run, last = 1, "0" if b == "1" else "1"
            out.append(last)
    return "".join(out)


def runs(sheet, row, scale=1.0):
    """levels and clocks of a frame, from where it leaves rest to where it comes back for good"""
    t, out = unit(sheet) * scale, []
    for level, n in shapes(sheet, row):
        if out and out[-1][0] == level:
            out[-1][1] += n * t
        else:
            out.append([level, n * t])
    rest = int(sheet.rest)
    while out and out[-1][0] == rest:
        out.pop()
    return out[1:] if out and out[0][0] == rest else out        # code manchester may start at rest


class Stream:
    """bits of a frame a receiver takes from levels, stuffed ones left out

    known bits end where a line comes back to rest, `fill` is how rest reads on from there"""

    def __init__(self, sheet, heard):
        self.sheet, self.rest = sheet, int(sheet.rest)
        self.known, self.fill, self.ends = "", "", None
        self.at, self.run, self.last = 0, 0, ""
        t = unit(sheet)
        if not heard or heard[0][0] == self.rest:
            raise Wrong("silence")
        if sheet.code == "pulse":
            self.pulses(heard, t)
            return
        levels = []
        for level, clocks in heard:
            n = max(1, round(clocks / t))
            if abs(clocks - n * t) > 0.1 * t + sheet.error * clocks + 1:
                raise Wrong("time")
            levels += [level] * n
        getattr(self, sheet.code)(levels)
        if sheet.code != "uart":
            lead = "".join(map(str, sheet.lead))
            if "".join(self.raw() for _ in lead) != lead:
                raise Wrong("lead")

    def plain(self, levels):
        self.known, self.fill = "".join(map(str, levels)), str(self.rest)

    def flip(self, levels):
        flips = [a != b for a, b in zip([self.rest] + levels, levels + [self.rest])]
        kind = int(self.sheet.kind)
        self.known, self.fill = "".join(str(kind if f else 1 - kind) for f in flips), str(1 - kind)
        self.ends = len(levels), len(flips)

    def manchester(self, levels):
        rise = self.sheet.kind == "rise"
        if self.sheet.lead[0] ^ rise == self.rest:
            levels = [self.rest] + levels       # nobody sees a first half at rest
        levels = levels + [self.rest] * (len(levels) % 2)
        if any(a == b for a, b in zip(levels[::2], levels[1::2])):
            raise Wrong("code")
        self.known = "".join(str(int((b == 1) == rise)) for b in levels[1::2])

    def biphase(self, levels):
        more = not len(levels) % 2          # a last flip may start one more bit
        levels = levels + [self.rest] * (1 if len(levels) % 2 else 2)
        if any(a == b for a, b in zip([self.rest] + levels[1::2], levels[::2])):
            raise Wrong("code")
        kind = int(self.sheet.kind)
        self.known = "".join(str(kind if a != b else 1 - kind) for a, b in zip(levels[::2], levels[1::2]))
        self.ends = len(self.known) - more, len(self.known)

    def uart(self, levels):
        s, out = self.sheet, ""
        n = s.char + (s.parity is not None)
        long = 1 + n + s.stop
        for at in range(0, len(levels), long):
            c = levels[at:at + long]
            c += [self.rest] * (long - len(c))
            if c[0] == self.rest or any(x != self.rest for x in c[1 + n:]):
                raise Wrong("character")
            out += "".join("1" if x == self.rest else "0" for x in c[1:1 + n])
        self.known = out

    def pulses(self, heard, t):
        s = self.sheet
        near = 0.1 * t + 1

        def like(clocks, n):
            return abs(clocks - n * t) <= near + s.error * clocks

        if s.lead:
            if len(heard) < 3 or not like(heard[0][1], s.lead[0]) or not like(heard[1][1], s.lead[1]):
                raise Wrong("lead")
            heard = heard[2:]
        marks = [c for _, c in heard[::2]]
        spaces = [c for _, c in heard[1::2]]
        if s.stop:
            if not like(marks.pop(), s.stop):
                raise Wrong("stop")
        else:
            spaces.append(None)
        for m, p in zip(marks, spaces):
            fits = [b for b in (0, 1) if like(m, s.pulse[2 * b]) and (p is None or like(p, s.pulse[2 * b + 1]))]
            if len(fits) != 1:
                raise Wrong("code")
            self.known += str(fits[0])

    def raw(self):
        b = self.known[self.at:self.at + 1] or self.fill
        self.at += 1
        if not b:
            raise Wrong("short")
        return b

    def take(self):
        b = self.raw()
        if self.sheet.stuff:
            most, kind = self.sheet.stuff
            self.run, self.last = self.run + 1 if b == self.last else 1, b
            if self.run == most and (kind == "equal" or (b == "1") == (kind == "ones")):
                self.run, self.last = 1, self.raw()
                if self.last == b:
                    raise Wrong("stuffing")
        return b

    def over(self):
        """nothing but rest may follow"""
        if self.ends:
            fits = self.at in self.ends or self.fill and self.at > self.ends[1]
        else:
            fits = self.at >= len(self.known) and (self.fill or self.at == len(self.known))
        if not fits:
            raise Wrong("long")
