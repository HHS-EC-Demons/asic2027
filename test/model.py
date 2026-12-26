# SPDX-License-Identifier: Apache-2.0
"""reference model of this chip, written from docs/isa.md without its rtl

time is counted in rising clock edges. instruction timing is not fixed by a manual,
so Timing picks it, and only results equal under every Timing can be held against rtl
"""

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
