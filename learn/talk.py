#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""lets two sides of a described protocol talk, and writes what our recorder hears, without any chip

usage talk.py sheet.txt seed > heard.txt
learn/bench.cpp does this with our Verilog, and this one is for quick tries
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from sheet import Sheet             # noqa: E402

CLK = 60e6
EXCHANGES, SECONDS = 40, 0.2    # a talk has at least so many exchanges and lasts at least so long
LONGER = 4e-3           # every other pause may be so many seconds longer
READ = 192              # clocks a host takes for a word of tape
STATUS = 1408           # and to look how many there are
TOKEN = 200             # and to ask for a mark
CHUNK = 64              # most words it reads before it looks again
FULL = 511              # so many changes after a mark our program stops its tape
OFTEN = 32              # a host sets a new mark once it has read more than this, with less of it left to read
BEAT = 100000           # clocks of silence until it sets one with a pair of words
AWAY = 15               # levels of ui0 to ui3, which nobody moves


class Side:
    """both sides of a protocol, a controller and a device with a clock of its own"""

    def __init__(self, text, seed):
        s = self.s = Sheet(text)
        self.rnd = random.Random(f"{seed}/talk")
        self.bit = CLK / s.rate
        self.unit = self.bit / 2 if s.code in ("manchester", "biphase", "clock") else self.bit
        self.data = s.wires.index("data")
        self.back = s.wires.index("back") if "back" in s.wires else self.data
        self.shared = bool(s.reply) and self.back == self.data
        self.rest = int(s.rest)
        self.idle = [1 if s.code == "clock" and w != "clock" else self.rest for w in s.wires]
        if s.select:
            self.idle[s.wires.index("select")] = int(not s.select[0])
        self.memory = [self.rnd.getrandbits(16) for _ in range(64)]
        self.par = s.parity
        self.edges = []                 # time, wire, level
        self.said = []                  # values of each exchange, for people who look for a fault

    # ---- values ----
    def times(self, f, v):
        if not f.times:
            return 1
        name, add = f.times
        return add if name is None else v[name][0] + add

    def draw(self):
        v = {}
        for f in self.s.send:
            if not f.name:
                continue
            if f.times:
                v[f.name] = [self.rnd.getrandbits(f.bits) for _ in range(self.times(f, v))]
            elif f.value is not None:
                v[f.name] = [f.value]
            else:
                v[f.name] = [self.rnd.randint(f.low, f.high)]
        return v

    def answer(self, v):
        """what a device says to these values"""
        sent = {f.name: f for f in self.s.send if f.name}

        def term(t, f, i, half):
            if not isinstance(t, tuple):
                return t
            if t[0] == "field":
                x = v[t[1]]
                return x[i if sent[t[1]].times else 0]
            each = 2 if f.bits > 16 else 1
            place = total(t[1], f, 0, 0) + i * each
            m = self.memory
            return m[place & 63] | m[place + 1 & 63] << 16 if each == 2 else m[place & 63]

        def total(expr, f, i, half):
            out = 0
            for op, t in expr:
                x = term(t, f, i, half)
                out = out + x if op == "+" else out - x if op == "-" else out ^ x
            return out

        return {f.name: [total(f.expr, f, i, 0) & f.mask for i in range(self.times(f, v))]
                for f in self.s.reply if f.name}

    def words(self, fields, v):
        """value and bits of each word of a frame, a check over all before it"""
        out, c = [], self.s.check
        for f in fields:
            if f.name:
                out += [(x, f.bits) for x in v[f.name]]
            else:
                state = c.start()
                for x, n in out:
                    state = c.step(state, x, n)
                out.append((c.end(state), c.bits))
        return out

    # ---- bits and levels ----
    def bits(self, words):
        out = []
        for x, n in words:
            b = [x >> i & 1 for i in (range(n) if self.s.low_first else range(n - 1, -1, -1))]
            out += b
            if self.par is not None:
                out.append((sum(b) + self.par) & 1)
        return out

    def stuffed(self, bits):
        if not self.s.stuff:
            return bits
        most, kind = self.s.stuff
        out, run, last = [], 0, -1
        for b in bits:
            run, last = run + 1 if b == last else 1, b
            out.append(b)
            if run == most and (kind == "equal" or last == (kind == "ones")):
                run, last = 1, 1 - b
                out.append(last)
        return out

    def shapes(self, words):
        """levels of a frame and how many units each lasts"""
        s, rest = self.s, self.rest
        out = []
        if s.code == "uart":
            for x, n in words:
                for at in range(0, n, s.char):
                    low = at if s.low_first else n - s.char - at
                    c = [x >> low + i & 1 for i in range(s.char)]
                    c = c if s.low_first else c[::-1]
                    if self.par is not None:
                        c.append((sum(c) + self.par) & 1)
                    out += [(1 - rest, 1)] + [(rest if b else 1 - rest, 1) for b in c] + [(rest, s.stop)]
            return out
        all_ = self.stuffed(self.bits(words))
        if s.code == "pulse":
            if s.lead:
                out += [(1 - rest, s.lead[0]), (rest, s.lead[1])]
            for b in all_:
                out += [(1 - rest, s.pulse[2 * b]), (rest, s.pulse[2 * b + 1])]
            if s.stop:
                out.append((1 - rest, s.stop))
            return out
        level = rest
        for b in s.lead + all_:
            if s.code == "plain":
                out.append((b, 1))
            elif s.code == "flip":
                level ^= b == int(s.kind)
                out.append((level, 1))
            elif s.code == "manchester":
                first = b ^ (s.kind == "rise")
                out += [(first, 1), (1 - first, 1)]
            else:
                out.append((1 - level, 1))
                level = 1 - level if b != int(s.kind) else level
                out.append((level, 1))
        return out

    # ---- time ----
    def drive(self, at, wire, level):
        self.edges.append((at, wire, int(level)))

    def talk(self, at, wire, words, scale):
        """one frame, returns when it ends"""
        unit, now, pos, rnd = self.unit * scale, self.rest, at, self.rnd
