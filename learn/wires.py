#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells roles of wires apart by when each of them moves"""

from bisect import bisect

from rule import Unknown
from tape import FULL, WIRES


def gaps(windows, wire):
    """times between two changes of one wire"""
    out = []
    for w in windows:
        t = [c for c, _ in w.wires[wire][1:]]
        out += [b - a for a, b in zip(t, t[1:])]
    return out


def regular(times):
    """a clock has even steps, and pauses which are longer"""
    if len(times) < 16:
        return False
    s = sorted(times)
    m = s[len(s) // 3]
    near = sum(0.75 * m - 1.5 <= t <= 1.25 * m + 1.5 for t in s)
    far = sum(t > 1.25 * m + 1.5 for t in s)
    return near + far >= 0.998 * len(s) and near > 6 * far


def framing(windows, wire, others, level, slack, least=0):
    """other wires move only while this one has another level than this, and pauses between differ more than when a first one of these moves

    no such pause is shorter than `least`"""
    held, rests, leads = 0, [], []
    for w in windows:
        edges = w.wires[wire]
        times = sorted(t for o in others for t, _ in w.wires[o][1:])
        i = 0
        for n, (t, v) in enumerate(edges):
            end = edges[n + 1][0] if n + 1 < len(edges) else w.end
            a, b = t + (slack if n else -1), end - (slack if n + 1 < len(edges) else -1)
            while i < len(times) and times[i] < t - slack:
                i += 1
            inside, first = 0, None
            while i < len(times) and times[i] <= end + slack:
                if times[i] >= end - slack and n + 1 < len(edges) and v == level:
                    break
                if a < times[i] < b:
                    inside, first = inside + 1, first or times[i]
                i += 1
            if v == level and inside:
                return 0
            if v == level and n and n + 1 < len(edges):
                rests.append(end - t)
            if v != level and n and n + 1 < len(edges):
                if inside < 2:
                    return 0
                held += 1
                leads.append(first - t)
    if len(rests) > 7 and (max(rests) < 1.2 * min(rests) or max(leads) - min(leads) > 2 * (max(rests) - min(rests)) + 10 * slack):
        return 0
    if rests and sorted(rests)[len(rests) // 2] < least:
        return 0
    return held


class Roles:
    """which wire is what, `data` holds one or two wires in no order"""

    def __init__(self, windows):
        self.windows = windows
        used = [w for w in range(WIRES) if any(len(x.wires[w]) > 1 for x in windows)]
        if not used or used != list(range(len(used))):
            raise Unknown("no wire moves, or one between others never does")
        self.count = len(used)
        self.steps = {w: gaps(windows, w) for w in used}
        busy = max(used, key=lambda w: len(self.steps[w]))
        self.clock = busy if len(used) > 1 and regular(self.steps[busy]) else None
        self.share(used)
        if self.clock is not None and any(self.alone(w) for w in self.data):
            self.clock = None           # a wire full of leads looks even as well
            self.share(used)
        if not 1 <= len(self.data) <= 2:
            sizes = sorted(len(w.clocks) for w in windows)
            cut = len(sizes) > 1 and sizes[len(sizes) // 2] > FULL - 9
            raise Unknown("an exchange is longer than our tape" if cut else "roles of wires stay open")

    def share(self, used):
        """tells a select wire from data"""
        self.select, self.active, rest = None, None, [w for w in used if w != self.clock]
        if len(rest) > 1:
            best = 0
            tick = sorted(self.steps[self.clock])[len(self.steps[self.clock]) // 3] if self.clock is not None else 0
            for w in rest:
                others = [o for o in used if o != w]
                small = min((sorted(self.steps[o])[len(self.steps[o]) // 20] for o in others if self.steps[o]), default=0)
                for level in (0, 1):
                    held = framing(self.windows, w, others, level, 0.4 * small, 1.5 * tick)
                    if held > best:
                        best, self.select, self.active = held, w, 1 - level
        self.data = [w for w in rest if w != self.select]

    def alone(self, wire):
        """does a wire move while its clock rests"""
        step = 2 * sorted(self.steps[self.clock])[len(self.steps[self.clock]) // 3]
        far = every = 0
        for w in self.windows:
            ticks = [t for t, _ in w.wires[self.clock][1:]]
            for t, _ in w.wires[wire][1:]:
                i = bisect(ticks, t)
                every += 1
                far += all(abs(x - t) > step for x in ticks[max(i - 1, 0):i + 1])
        return 2 * far > every
