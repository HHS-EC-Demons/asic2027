#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bits of wires with a clock, and where a request ends and its answer starts"""

from rule import Unknown, counted

CLK = 60e6
FEW = 6                 # exchanges we need at least
PAUSE = 1.6             # a clock rests if nothing moves for so many half periods


class Group:
    """one exchange, clocks without a pause, with a level of each data wire at each bit"""

    def __init__(self, times, window, early):
        self.start, self.end = times[0], times[-1]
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
        runs = [(w, t) for w, a, t, b in runs if t[0] - a > PAUSE * half and b - t[-1] > PAUSE * half and len(t) % 2 == 0]
        if len(runs) < FEW:
            raise Unknown(f"only {len(runs)} exchanges were heard as a whole")
        first = runs[0]
        edge = next(v for t, v in first[0].wires[roles.clock] if t == first[1][0])
        self.rest = 1 - edge
        self.half = sum(t[-1] - t[0] for _, t in runs) / sum(len(t) - 1 for _, t in runs)
        self.early = self.changes(runs)
        self.groups = [Group(t, w, self.early) for w, t in runs]
        self.rows = {d: [g.bits(g.window.wires[d]) for g in self.groups] for d in roles.data}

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

    def numbers(self, after):
        """lines rate, select and gap, in bits of a controller"""
        t, roles = 2 * self.half, self.roles
        out = [f"rate    {round(CLK / t)} 1%"]
        starts, ends = [g.start for g in self.groups], [g.end for g in self.groups]
        if roles.select is not None:
            leads, lags = [], []
            for i, g in enumerate(self.groups):
                edges = g.window.wires[roles.select][1:]
                on = max((c for c, v in edges if v == roles.active and c <= g.start + t / 4), default=None)
                off = min((c for c, v in edges if v != roles.active and c >= g.end - t / 4), default=None)
                if on is not None:
                    leads.append(g.start - on)
                    starts[i] = on
                if off is not None:
                    lags.append(off - g.end)
                    ends[i] = off
            if not leads or not lags:
                raise Unknown("a select wire never frames a whole exchange")
            lead, lag = (max(0, round(sum(x) / len(x) / t)) for x in (leads, lags))
            out.append(f"select  {'high' if roles.active else 'low'} {lead} {lag}")
        rests = [b - a for a, b, g, h in zip(ends, starts[1:], self.groups, self.groups[1:]) if g.window is h.window]
        least = min(rests) / t - (roles.select is None) if rests else 8
        return out + [f"gap     {max(1, int(least + 0.2))}"]


def grows(count):
