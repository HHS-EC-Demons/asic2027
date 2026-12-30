#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""cuts frames into fields of our language, once it is known what their bits do"""

from checks import pieces
from rule import PIECE, PLACES, WIDE, Unknown, columns, number


class Item:
    """a field of a frame, `src` tells where an answer gets it from"""

    def __init__(self, name, bits, times="", value=None, src="", span=None):
        self.name, self.bits, self.times, self.value, self.src, self.span = name, bits, times, value, src, span

    def __str__(self):
        tail = f"={self.src}" if self.src else f"={self.value}" if self.value is not None else ""
        return f"{self.name}:{self.bits}{self.times}{tail}"


class Range:
    """a count with more values than were heard, since a longest frame may not have come yet"""

    def __init__(self, ask, count, low, step, least):
        still = quiet(ask)
        a, b = count.at, count.at + count.bits
        if step > 1:
            a, b = a // step * step, -(-b // step) * step
        elif ask.may is not None:
            if b > max(ask.may):
                raise Unknown("a count stands behind all fields")
            a, b = max(p for p in ask.may if p <= a), min(p for p in ask.may if p >= b)
        values = [number(r[a:b], low) for r in ask.rows]
        most, few = max(values), min(values)
        rare = 0.005 ** (1 / len(values))       # a longest frame may not have come yet, 1 of 200 lies above this
        self.high = max(-(-(most - few + 1) // rare) + few - 1, most)
        self.low = 0 if few == 1 and rare < 1 - 1 / most else few if few < 2 else max(few - int(self.high - most), 0)
        self.low, self.high = max(self.low, few - min(count.values) + least), int(self.high)
        while b - a < self.high.bit_length() and step == 1 and ask.may is None:
            at = b if low else a - 1            # zeros above a count belong to it
            if not 0 <= at < ask.head or not still[at] or ask.rows[0][at] == "1":
                break
            a, b = (a, b + 1) if low else (a - 1, b)
        self.high = min(self.high, (1 << b - a) - 1)
        self.a, self.b = a, b
        self.add = count.values[0] - values[0]
        if any(v + self.add != c for v, c in zip(values, count.values)):
            raise Unknown("a count shares its field with other bits")


def quiet(side):
    every = (1 << len(side.rows)) - 1
    return [c in (0, every) for c in columns(side.rows, side.head)]


class Cuts:
    """places where fields of a head end"""

    def __init__(self, side, low, step, weights, k):
        self.side, self.low, self.step = side, low, step
        self.still = quiet(side)
        self.at = {0, side.head} | {p for p in side.must if p < side.head}
        self.solid = []                 # numbers nobody may cut
        self.weights = weights
        self.unit = k if weights else step
        for j in range(1, side.head):
            if self.still[j] != self.still[j - 1]:
                self.at.add(j)
            elif weights and not self.still[j]:
                x, y = weights[j - 1], weights[j]
                if (y != (x + 1) % k) if low else (x != (y + 1) % k):
                    self.at.add(j)

    def keep(self, a, b):
        """one number from a to b"""
        self.solid.append((a, b))
        self.at = {p for p in self.at if not a < p < b or p in self.side.must} | {a, b}

    def allows(self, p):
        """may a field have its lowest bit at this end"""
        if self.side.may is not None:
            return p in self.side.may
        if not self.weights:
            return p % self.step == 0
        i = p if self.low else p - 1
        return not 0 <= i < self.side.head or self.still[i] or self.weights[i] == 0

    def broken(self):
        if any(a < p < b for a, b in self.solid for p in self.at):
            return True
        return not self.at <= self.side.may if self.side.may is not None else any(p % self.step for p in self.at)

    def spans(self):
        ends = sorted(self.at)
        return list(zip(ends, ends[1:]))


def join(ask, say, links):
    """a cut in a copy is a cut in what was copied"""
    while True:
        size = len(ask.at) + len(say.at)
        for k in links:
            for t in range(k.bits + 1):
                if k.to + t in say.at or k.at + t in ask.at:
                    say.at.add(k.to + t)
                    ask.at.add(k.at + t)
        if len(ask.at) + len(say.at) == size:
            return


def shorten(cuts, a, b, flips=""):
    """cuts a long piece, into parts of one size if all of it repeats"""
    n, unit = b - a, cuts.unit
    best = max(PIECE // unit * unit, unit)
    size = best
    if n > 2 * PIECE:
        for w in [w for w in range(best, 2, -1)] + [w for w in range(best + 1, WIDE + 1)]:
            if n % w == 0 and w % unit == 0 and all(flips[i] == flips[i + w] for i in range(len(flips) - w)):
                size = w
                break
    marks = range(a + size, b, size) if cuts.low else range(b - size, a, -size)
    cuts.at |= set(marks)
