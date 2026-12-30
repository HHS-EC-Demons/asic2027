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
