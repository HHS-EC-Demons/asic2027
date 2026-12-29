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
