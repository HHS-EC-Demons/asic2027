#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bits of wires without a clock, told from how long each level lasts"""

from collections import Counter

from rule import Unknown

CLK = 60e6
STRAY = 0.32            # an edge may stand so many units away from its place, two of them stray and a clock is off
LONGEST = 20            # units of a longest character with its stop bits


class Frame:
    """what one side says in one go, `bits` in order of time"""

    def __init__(self, wire, window, start, unit, units, bits, more, after):
        self.wire, self.window = wire, window
        self.start, self.unit = start, unit         # clocks
        self.units, self.bits = units, bits         # length and bits known for sure
        self.more = more                            # bits which may follow without a level change
        self.after = after                          # clock of an edge behind it

    @property
    def end(self):
        return self.start + self.units * self.unit


def first_class(values):
    """middle of a group of shortest times"""
    s = sorted(values)
    i = 1
    while i < len(s) and s[i] - s[i - 1] <= 0.06 * s[0] + (70 if s[i] > 2048 else 1.5):
        i += 1
    return sum(s[:i]) / i


def unit_of(marks, spaces):
    """clocks of a unit, so times are whole units, give or take a fifth"""
    fits = []
    for small in (first_class(marks), first_class(spaces)):
        for n in range(1, 7):
            u = small / n
            near = [t / u for t in marks + spaces if t < 9 * u]
            good = sum(abs(x - max(1, round(x))) <= 0.23 + 0.02 * x + 2 / u for x in near)
            if near and good > 0.93 * len(near):
                whole = [(t, max(1, round(t / u))) for t in marks + spaces if t < 9 * u]
                fits.append(sum(t for t, _ in whole) / sum(k for _, k in whole))
                break
    if not fits:
        raise Unknown("times between level changes are no multiples of one unit")
    return max(fits)


def fit(times, places):
    """a line through edges, returns clock of place 0, clocks of a unit and how far edges stray"""
    n = len(times)
    if n < 2 or places[0] == places[-1]:
        return None
    mt, mp = sum(times) / n, sum(places) / n
    pp = sum((p - mp) ** 2 for p in places)
    u = sum((t - mt) * (p - mp) for t, p in zip(times, places)) / pp
    start = mt - u * mp
    return start, u, max(abs(t - start - u * p) for t, p in zip(times, places)) / u
