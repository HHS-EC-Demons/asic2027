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


class Timed:
    """edges of data wires, cut where a line rests for long"""

    def __init__(self, roles):
        self.roles = roles
        last = sorted((b[0] - a[0], a[1]) for w in roles.windows for d in roles.data
                      for a, b in zip(w.wires[d], w.wires[d][1:]))[-10:]
        self.rest = Counter(v for _, v in last).most_common(1)[0][0]
        self.marks, self.spaces = [], []
        for w in roles.windows:
            for d in roles.data:
                e = w.wires[d]
                for a, b in zip(e[1:], e[2:]):
                    (self.spaces if a[1] == self.rest else self.marks).append(b[0] - a[0])
        if len(self.marks) < 20 or len(self.spaces) < 20:
            raise Unknown("too few level changes")
        self.unit = unit_of(self.marks, self.spaces)

    def bursts(self, most):
        """clocks of edges without a rest of more than `most` units, first one leaves rest, with clock of an edge behind"""
        for w in self.roles.windows:
            for d in self.roles.data:
                e = w.wires[d]
                i = 1
                last = w.start
                while i < len(e):
                    if e[i][1] == self.rest:
                        last, i = e[i][0], i + 1
                        continue
                    j = i
                    while j + 2 < len(e) and e[j + 2][0] - e[j + 1][0] <= most * self.unit:
                        j += 2
                    whole = e[i][0] - last > most * self.unit and j + 1 < len(e)
                    after = e[j + 2][0] if j + 2 < len(e) else w.end
                    if whole and after - e[j + 1][0] > most * self.unit:
                        yield d, w, [t for t, _ in e[i:j + 2]], after
                    if j + 1 >= len(e):
                        break
                    last, i = e[j + 1][0], j + 2


# ---- manchester and biphase ----
def halves(talk):
    """each bit has two halves, an edge in every middle or at every start, yields code, its opposite and frames"""
    counts = Counter(min(round(m / talk.unit), 9) for m in talk.marks)
    if counts[1] + counts[2] < 0.99 * sum(counts.values()):
        return
    seen = []
    for d, w, times, after in talk.bursts(2.6):
        places, p = [0], 0
        for a, b in zip(times, times[1:]):
            p += max(1, round((b - a) / talk.unit))
            places.append(p)
        got = fit(times, places)
        if got and got[2] < STRAY:
            seen.append((d, w, got, set(places), places[-1], after))
    for shift in (0, 1):                # a first edge is a start of a bit, or its middle
        frames = []
        for d, w, (start, unit, _), there, last, after in seen:
            if all(p in there for p in range(1 - shift, last + 1, 2)):
                n = (last + shift + 1) // 2
                bits, level = "", talk.rest if shift else 1 - talk.rest
                for i in range(n):
                    if i and 2 * i - shift in there:
                        level ^= 1
                    level ^= 1
                    bits += str(level)
                frames.append(Frame(d, w, start - shift * unit, unit, 2 * n, bits, 0, after))
        if len(frames) > 0.9 * len(seen) > 0:
            yield ["manchester rise"], ["manchester fall"], frames
    frames = []
    for d, w, (start, unit, _), there, last, after in seen:
        if all(p in there for p in range(0, last + 1, 2)):
            n = (last + 1) // 2
            bits = "".join(str(int(2 * i + 1 in there)) for i in range(n))
            frames.append(Frame(d, w, start, unit, 2 * n, bits, 1 - last % 2, after))
    if len(frames) > 0.9 * len(seen) > 0:
        yield ["biphase 1"], ["biphase 0"], frames
