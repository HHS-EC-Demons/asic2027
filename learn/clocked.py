#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bits of wires with a clock, and where a request ends and its answer starts"""

from bisect import bisect
from math import lgamma

from rule import Unknown, counted
from turns import quiet

CLK = 60e6
FEW = 6                 # exchanges we need at least
PAUSE = 1.6             # a clock rests if nothing moves for so many half periods
PARTS = 10              # a longest delay behind an edge of a clock is cut into so many, to compare two sides


def habit(counts):
    """log of how likely such counts are if nothing is known about their shares"""
    return lgamma(len(counts)) - lgamma(len(counts) + sum(counts)) + sum(lgamma(1 + n) for n in counts)


class Group:
    """one exchange, clocks without a pause, with a level of each data wire at each bit"""

    def __init__(self, times, window, early, after):
        self.start, self.end, self.after = times[0], times[-1], after
        self.times, self.window = times, window
        self.size = len(times) // 2
        self.take = times[0 if early else 1::2]

    def bits(self, edges):
        out, i = [], 0
        for t in self.take:
            while i + 1 < len(edges) and edges[i + 1][0] < t:
                i += 1
            out.append(edges[i][1])
        return "".join(map(str, out))


class Clocked:
    """all exchanges heard from start to end"""

    def __init__(self, roles):
        self.roles, windows = roles, roles.windows
        steps = sorted(b[0] - a[0] for w in windows for e in [w.wires[roles.clock]] for a, b in zip(e[1:], e[2:]))
        self.half = half = steps[len(steps) // 2]
        runs = []
        for w in windows:
            run, last = [], w.start
            for t, level in w.wires[roles.clock][1:]:
                if run and t - run[-1] > PAUSE * half:
                    runs.append((w, last, run, t))
                    last, run = run[-1], []
                run.append(t)
            if run:
                runs.append((w, last, run, w.end))
        ends = {id(t): b for _, _, t, b in runs}
        runs = [(w, t) for w, a, t, b in runs if t[0] - a > PAUSE * half and b - t[-1] > PAUSE * half and len(t) % 2 == 0]
        if len(runs) < FEW:
            raise Unknown(f"only {len(runs)} exchanges were heard as a whole")
        first = runs[0]
        edge = next(v for t, v in first[0].wires[roles.clock] if t == first[1][0])
        self.rest = 1 - edge
        self.half = sum(t[-1] - t[0] for _, t in runs) / sum(len(t) - 1 for _, t in runs)
        self.early = self.changes(runs)
        self.groups = [Group(t, w, self.early, ends[id(t)]) for w, t in runs]
        self.rows = {d: [g.bits(g.window.wires[d]) for g in self.groups] for d in roles.data}
        self.late = self.lags(roles.data[0]) if len(roles.data) == 1 else []

    def changes(self, runs):
        """data changes behind one kind of edge of a clock, a receiver takes bits at another"""
        votes = [0, 0]
        for w, times in runs:
            for d in self.roles.data:
                i = 0
                for t, _ in w.wires[d][1:]:
                    while i < len(times) and times[i] <= t:
                        i += 1
                    if 0 < i < len(times):
                        votes[i & 1] += 1           # 1 behind a first edge
        if votes[0] == votes[1] == 0:
            raise Unknown("no data moves while a clock runs")
        return votes[0] > votes[1]

    def lags(self, wire):
        """for each exchange, which bit starts with each change of a wire and how long this comes behind an edge of a clock"""
        out = []
        for g in self.groups:
            edges, row = g.times[1::2] if self.early else g.times[::2], []
            for t, _ in g.window.wires[wire][1:]:
                i = bisect(edges, t) - 1
                if g.start < t <= g.end and i >= 0:
                    row.append((i + self.early, (t - edges[i]) / self.half))
            out.append(row)
        return out

    def driven(self, asks, after):
        """does another side move a shared wire behind a request, odds in nats, as each side has habits of its own in how late it moves"""
        most = max((lag for row in self.late for _, lag in row), default=0) + 1e-9
        two = [[0] * PARTS, [0] * PARTS]
        for ask, row in zip(asks, self.late):
            for i, lag in row:
                two[i >= len(ask) + after][min(max(int(lag / most * PARTS), 0), PARTS - 1)] += 1
        return habit(two[0]) + habit(two[1]) - habit([a + b for a, b in zip(*two)])

    def numbers(self, after):
        """lines rate, select and gap, in bits of a controller"""
        t, roles, leads, lags, rests = 2 * self.half, self.roles, [], [], []
        out = [f"rate    {round(CLK / t)} 1%"]
        for g in self.groups:
            end, after = g.end, g.after
            if roles.select is not None:
                edges = g.window.wires[roles.select][1:]
                on = max((c for c, v in edges if v == roles.active and c <= g.start + t / 4), default=None)
                off = min((c for c, v in edges if v != roles.active and c >= g.end - t / 4), default=None)
                if on is not None:
                    leads.append((g.start - on) / t)
                if off is None:
                    continue
                lags.append((off - g.end) / t)
                end, after = off, min((c for c, v in edges if v == roles.active and c > off), default=g.window.end)
            if after < g.window.end:
                rests.append((after - end) / t - (roles.select is None))
        if roles.select is not None:
            if not leads or not lags:
                raise Unknown("a select wire never frames a whole exchange")
            lead, lag = (max(0, round(sum(x) / len(x))) for x in (leads, lags))
            out.append(f"select  {'high' if roles.active else 'low'} {lead} {lag}")
        return out + [f"gap     {quiet(rests)}"]


def grows(count):
    """how words of a count may be shared out between a request and its answer"""
    if not count:
        return [0]
    each = count.each[0]
    return [each, 0] + ([each // 2] if each % 2 == 0 else [])


def runs_of_ones(rows, up, values, first, last):
    """places where all rows stay at 1, places move by `up` for each repeated word"""
    out, start = [], None
    for x in range(first, last + 1):
        quiet = x < last and all(r[x + up * c] == "1" for r, c in zip(rows, values))
        if quiet and start is None:
            start = x
        if not quiet and start is not None:
            out.append((start, x))
            start = None
    return out


def splits(clocked, low):
    """ways to share clocks between a request and an answer, yields requests, answers, clocks between, ones an answer may hold more"""
    roles, sizes = clocked.roles, [g.size for g in clocked.groups]
    if len(roles.data) == 2:
        yield from apart(clocked, low)
        return
    rows = clocked.rows[roles.data[0]]
    count = counted(rows, [""] * len(rows), low)
    values = count.values if count else [0] * len(rows)
    base = count.base[0] if count else sizes[0]
    first = count.at + count.bits if count else 1
    for up in grows(count):
        for a, b in runs_of_ones(rows, up, values, first, base):
            ends = [(a + up * c, b + up * c) for c in values]
            asks = [r[:x] for r, (x, _) in zip(rows, ends)]
            if any(y < len(r) for r, (_, y) in zip(rows, ends)):        # something has to come behind this rest
                yield asks, [r[y:] for r, (_, y) in zip(rows, ends)], b - a, b - a
                continue
            for n in range(1, min(b - a, 4)):       # or an answer looks like rest
                yield asks, ["1" * n] * len(rows), b - a - n, 0
    yield rows, None, 0, 0


def apart(clocked, low):
    """an answer has a wire of its own, which rests at 1 until then, and a request leaves its last bit standing"""
    pair = clocked.roles.data
    ends = {d: [max((i for i in range(1, len(r)) if r[i] != r[i - 1]), default=0) for r in clocked.rows[d]] for d in pair}
    begins = {d: [r.find("0") if "0" in r else len(r) for r in clocked.rows[d]] for d in pair}
    d, a = min((pair, pair[::-1]), key=lambda p: sum(e > b for e, b in zip(ends[p[0]], begins[p[1]])))
    rows, says = clocked.rows[d], clocked.rows[a]
    count = counted(rows, [""] * len(rows), low, max(ends[d]) + 1)
    values = count.values if count else [0] * len(rows)
    least = count.at + count.bits if count else 1
    for up in grows(count):
        x = max(least, max(e + 1 - up * c for e, c in zip(ends[d], values)))
        y = min(b - up * c for b, c in zip(begins[a], values))
        if x <= y:
            clocked.back = a
            yield [r[:x + up * c] for r, c in zip(rows, values)], [r[y + up * c:] for r, c in zip(says, values)], y - x, y - x
