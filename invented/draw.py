#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws wire protocols nobody has planned, knows nothing about our chip

usage draw.py seed first count, prints descriptions in words of docs/describe.md
"""

import copy
import hashlib
import math
import sys

ROUND = (1, 1.2, 1.25, 1.5, 1.6, 2, 2.4, 2.5, 3, 3.2, 4, 4.8, 5, 6, 6.4, 7.5, 8, 9.6)
BAUD = (1200, 2400, 4800, 9600, 19200, 31250, 38400, 57600, 115200, 230400, 250000, 460800, 500000, 921600,
        1000000, 1500000, 2000000, 3000000)
POLYS = {4: (0x3, 0xF), 5: (0x05, 0x15, 0x09), 6: (0x03, 0x27, 0x2F), 7: (0x09, 0x65), 8: (0x07, 0x1D, 0x2F, 0x31, 0x9B, 0xD5),
         10: (0x233,), 11: (0x385,), 12: (0x80F,), 14: (0x0805,), 15: (0x4599,), 16: (0x1021, 0x8005, 0x3D65, 0xC867)}


class Dice:
    """random numbers from sha256, alike on every machine"""

    def __init__(self, seed):
        self.seed, self.n, self.pool = str(seed), 0, b""

    def below(self, n):
        if len(self.pool) < 8:
            self.pool += hashlib.sha256(f"{self.seed}/{self.n}".encode()).digest()
            self.n += 1
        v, self.pool = int.from_bytes(self.pool[:8], "big"), self.pool[8:]
        return v % n

    def pick(self, *of):
        return of[self.below(len(of))]

    def between(self, a, b):
        return a + self.below(b - a + 1)

    def chance(self, percent):
        return self.below(100) < percent

    def weigh(self, **of):
        k = self.below(sum(of.values()))
        for name, w in of.items():
            if k < w:
                return name
            k -= w


def rate(d, low, high):
    """on a log scale, mostly round numbers"""
    r = low * (high / low) ** (d.below(1 << 30) / (1 << 30))
    if d.chance(30):
        return int(float(f"{r:.2e}"))
    step = 10 ** math.floor(math.log10(r))
    return int(min((k * s for k in ROUND for s in (step, step * 10)), key=lambda v: abs(math.log(v / r))))


def field(d, bits, char, few, many):
    """size of a field, whole characters behind start bits"""
    if not char:
        return d.between(few, many)
    return char * d.between(1, max(1, min(many, 16) // char))
