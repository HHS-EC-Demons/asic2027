# SPDX-License-Identifier: Apache-2.0
"""two of our chips inside one fpga speak drawn protocols with each other, each on a clock of its own

tools/describe.py writes two programs from each description, one asks and one answers, and a host on each side compares
all words, web/pair.js holds a same conversation in a browser
"""

import collections
import csv
import hashlib
import random
import re
import types

import asm
import describe
import line
import lottery
from lines import Limit
from sheet import Sheet

SEED = "f0ebcb8c1cecf41385ffd8e2b34037549fad5b035d2374b947ac23c2adcc5cb6"      # drand's round 35220987, see docs/invented.md
KHZ = 60000, 60000 * 170 / 171      # clocks of both chips
TURNS = 4                           # exchanges in each protocol
STEP = 17000                        # clocks between two edges while we compare both clocks
STOPPED = "stopped"                 # our compiler names a limit in place of a program
SHOWN = 294                         # a short protocol for a figure
PLACES = 64                         # words of memory an answer can read
ROOM = 15                           # words a queue takes at once

# pins of this bitstream, all end inside, see pair/mate.v
JOINED, REST, TURN = range(38, 42), range(42, 46), range(46, 50)
SELECT, DATA, CLOCK, BACK, AWAKE, FOUGHT = range(50, 56)


# ---- what both sides say, each field by its name with a list of its words

def times(f, known):
    if not f.times:
        return 1
    return (known[f.times[0]][0] if f.times[0] else 0) + f.times[1]


def request(s, rnd, turn):
    """any request, a first one with fewest words and a second one with most"""
    sent, counts = {}, {f.times[0] for f in s.send + s.reply if f.times}
    for f in s.send:
        if f.name:
            edge = f.value if f.value is not None else (f.low, f.high)[turn] if f.name in counts and turn < 2 else None
            sent[f.name] = [rnd.randint(f.low, f.high) if edge is None else edge for _ in range(times(f, sent))]
    return sent


def value(expr, field, place):
    v = 0
    for op, term in expr:
        if isinstance(term, tuple):
            term = field(term[1]) if term[0] == "field" else place(value(term[1], lambda name: field(name, 0), None))
        v = v + term if op == "+" else v - term if op == "-" else v ^ term
    return v


def reply(s, sent, memory):
    """what an answer to this request has to be"""
    out = {}
    for f in s.reply:
        if f.name:
            wide, all_ = f.bits > 16, out.setdefault(f.name, [])
            for i in range(times(f, sent)):
                all_.append(f.mask & value(
                    f.expr, lambda name, i=i: sent[name][i if i < len(sent[name]) else 0],
                    lambda at, i=i: memory[(at + i * (1 + wide)) % PLACES] + (memory[(at + 2 * i + 1) % PLACES] << 16) * wide))
    return out


def told(fields, values):
    """words of a frame which pass a host, while constants and checks stay on our chip"""
    all_ = [(f, v) for f in fields if f.name and (f.times or f.value is None) for v in values[f.name]]
    return [h for f, v in all_ for h in ((v & 0xFFFF, v >> 16) if f.bits > 16 else (v,))]


def seconds(s):
    """no exchange takes longer, even with as many bits as a code may stuff in"""
    a, b, c, d = s.pulse if s.pulse else (1, 0, 0, 0)
    bit = (s.char + 2 + s.stop) / s.char if s.char else max(a + b, c + d)
    bits = sum((f.bits + 1) * (s.words(f)[1] if f.times else 1) for f in s.send + s.reply)
    return (2 * bits * bit + 200 + 2 * s.gap + 2 * s.after[1]) / s.rate


# ---- both chips behind one bridge

def show(pin, what):
    return bytes([ord("W"), pin, line.SHOW[what]])


class Side(line.Bench):
    """host port of one chip"""

    def __init__(self, both, second):
        super().__init__(both.port)
        self.both = both
        self.way = bytes([ord("I"), line.WIRE["ui5"], line.HEAR["high" if second else "bridge"]]) + \
            show(SELECT, "frame cs" if second else "high") + \
            bytes([ord("I"), line.WIRE["frame miso"], BACK if second else line.HEAR["bridge"]])

    def frame(self, data, wait=None, before=b""):
        """a frame for this chip, right behind some commands of one letter"""
        way = b"" if self.both.at is self else self.way
        self.both.at, n = None, len(way) // 3 + len(before)
        got = self.ask(way + before + b"S" + len(data).to_bytes(2, "big") + bytes(data), n + len(data), wait)
        if got[:n] != way[::3] + before:
            raise line.Lost(f"our bridge answered {got[:n]}, press reset and start again")
        self.both.at = self
        return got[n:]

    def load(self, prog, poly):
        self.send([0x10, 0, 0], [h for w in prog.code for h in (w & 0xFFFF, w >> 16)])
        for at, v in prog.data.items():
            self.write(at, [v])
        self.polynomial(0, poly)

    def room(self):
        """our program took all words of queue 0"""
        return self.status()["queues"] >> 8 & 1


class Both:
    """our bridge, both chips, and four wires which join these inside our fpga"""

    def __init__(self, bench):
        self.b, self.port, self.at = bench, bench.port, None
        self.sides = Side(self, False), Side(self, True)
        self.ready()

    def ready(self):
        self.at = None
        self.b.free()
        for i, pin in enumerate(JOINED):
            self.b.join(f"uio{i}", pin)
        for pin in TURN:
            self.b.show(pin, "low")
        self.b.show(DATA, "frame mosi")
        self.b.show(CLOCK, "frame sck")
        for pin in (*REST, SELECT, AWAKE, FOUGHT):
            self.b.show(pin, "high")
        self.b.play(noise(2, 2))
        self.b.hear("ui0", "play0")         # so our recorder tells when our player turns a wire

    def fresh(self, levels=(1, 1, 1, 1)):
        """both chips begin anew, each joined wire rests at its level, and our recorder starts"""
        self.at = None
        said = [show(AWAKE, "low"), b"X", *(show(pin, "high" if v else "low") for pin, v in zip(REST, levels)),
                show(FOUGHT, "high"), show(AWAKE, "high"), show(FOUGHT, "low"), b"A"]
        if self.b.ask(b"".join(said), len(said)) != bytes(c[0] for c in said):
            raise line.Lost("our bridge lost a command, press reset and start again")

    def fought(self):
        """1 if both chips drove one wire apart since they began"""
        return self.b.levels() >> FOUGHT & 1

    def player(self, entries):
        """gives our player these entries and starts none"""
        n = len(entries) // 3
        if self.b.ask(b"P" + n.to_bytes(2, "big") + entries, 1) != b"P":
            raise line.Lost("our player took no entries, press reset and start again")

    def clocks(self, edges):
        """clocks of our first chip while our second one counts as many of its own, by falls it makes on a joined wire"""
        self.fresh()
        two = self.sides[1]
        two.load(asm.assemble(f"wire out=uio0\nmov p, {STEP}\nmov q, {STEP}\nloop: do 1 {{ p: d0 ; q: d1 }}\njmp loop"), 0)
        two.start()
        self.port.sleep(2 * STEP * (edges + 1) / KHZ[1] / 1000)
        rec = self.b.recorded(2 * edges + 1)
        falls = [t for (t, v), (_, was) in zip(rec[1:], rec) if was & ~v & 1]
        if len(falls) < 2:
            raise line.Lost("our second chip moved no wire, press reset and start again")
        return falls[-1] - falls[0], 2 * STEP * (len(falls) - 1)


def noise(first, clocks):
    """entries for our player, wire 0 is high for so many clocks after so many others"""
    out = []
    for n, level in ((first, 0), (clocks, 1), (2, 0)):
        while n:
            part = n if n < 1 << 20 else min(n - 2, (1 << 20) - 1)      # an entry lasts 2 clocks at least
            out.append((part << 4 | level).to_bytes(3, "big"))
            n -= part
    return b"".join(out)


def scaled(text, khz):
    """this description for a chip on another clock, as our compiler counts clocks of 60 mhz"""
    return re.sub(r"(?m)^(rate\s+)(\d+)", lambda m: f"{m[1]}{round(int(m[2]) * KHZ[0] / khz)}", text)
