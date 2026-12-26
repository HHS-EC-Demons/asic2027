# SPDX-License-Identifier: Apache-2.0
"""reference model of this chip, written from docs/isa.md without its rtl

time is counted in rising clock edges. instruction timing is not fixed by a manual,
so Timing picks it, and only results equal under every Timing can be held against rtl
"""

import copy
import heapq
import random

X, Y, Z, P, Q, IO, T, H, PINS, MODE, GUARD, ID, STAT, PC, NOW, ZERO = range(16)
M16 = 0xFFFF
SEE = 3         # clocks from pad change to a level inside
PAD = 1         # clocks from an event to its pad change
NET = 1         # clocks from an event to a net level inside
NONE = 31


class Timing:
    """clocks each instruction takes, drawn from lo to hi"""

    def __init__(self, lo=3, hi=3, seed=0):
        self.lo, self.hi = lo, hi
        self.rand = random.Random(seed)

    def __call__(self):
        return self.rand.randint(self.lo, self.hi)


def reverse(v, n=16):
    return int(f"{v:0{n}b}"[::-1], 2)


def alu(fn, a, b):
    if fn == 0:
        return b
    if fn == 1:
        return a + b & M16
    if fn == 2:
        return a - b & M16
    if fn == 3:
        return a & b
    if fn == 4:
        return a | b
    if fn == 5:
        return a ^ b
    if fn == 6:
        return a << b & M16 if b < 16 else 0
    if fn == 7:
        return a >> b if b < 16 else 0
    if fn == 8:
        return reverse(a) >> (b & 15)
    if fn == 9:
        return bin(a & b).count("1") & 1
    raise ValueError(f"no such function {fn}")


def crc(state, poly, data, bits):
    for i in range(bits):
        low = (state ^ data >> i) & 1
        state = state >> 1 ^ (poly if low else 0)
    return state


def holds(cond, a, n):
    """branch and claim conditions"""
    return [a == n, a != n, a < n, a >= n, a >> (n & 15) & 1 == 1, a >> (n & 15) & 1 == 0,
            a != 1, True][cond]


class Mode:
    """line coding options in a mode word"""

    def __init__(self, v):
        self.word = v
        self.inv_in, self.inv_ck, self.inv_out = v & 1, v >> 1 & 1, v >> 2 & 1
        self.lsb, self.nrzi, self.diff = v >> 3 & 1, v >> 4 & 1, v >> 5 & 1
        self.od, self.sync, self.limit = v >> 6 & 1, v >> 7 & 1, v >> 8 & 1
        self.stuff, self.same, self.tape = v >> 9 & 7, v >> 12 & 1, v >> 13 & 1


AT_ONCE, ON_P, ON_Q, RISE, FALL, EDGE, HIGH = range(1, 8)
PUT, PUTN, D0, D1, DZ, DCOPY, DFLIP = range(1, 8)
IS0, IS1, ISOUT, ISMATCH, ISSAME, ISFLIP, ISPAIR = range(1, 8)


class Event:
    def __init__(self, v):
        self.trig, self.get = v >> 9, v >> 8 & 1
        self.data, self.ck, self.claim = v >> 5 & 7, v >> 3 & 3, v & 7


class Burst:
    def __init__(self, w, start):
        self.first, self.stream, self.n = w >> 29 & 1, w >> 28 & 1, (w >> 24 & 15) + 1
        self.events = [Event(w >> 12 & 0xFFF)] + ([Event(w & 0xFFF)] if w & 0xFFF else [])
        self.puts = any(e.data in (PUT, PUTN) or e.claim == ISMATCH for e in self.events)
        self.gets = any(e.get for e in self.events)
        self.start = start      # first clock an event may fire
        self.at = self.round = self.word = self.got = self.bit = 0
        self.moved = None       # time of next event after an edge in sync mode


class Thread:
    def __init__(self, slot, pc):
        self.slot, self.pc = slot, pc
        self.r = [0] * 16
        self.mode = Mode(0)
        self.t = self.late = 0
        self.run = None
        self.failed = False     # a burst failed and h is still to be taken
        self.out = self.word = None     # waiting to go out, and delivered
        self.last = 0           # level at last get
        self.count = self.prior = 0     # bits counted for stuffing
        self.pending = {}
        self.family = {self}
        self.ready = 0
        self.blocked = False

    @property
    def alone(self):
        return len(self.family) == 1

    def copy(self, slot):
        th = copy.copy(self)
        th.slot, th.r, th.pending, th.run = slot, list(self.r), dict(self.pending), copy.copy(self.run)
        return th
