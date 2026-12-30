#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""frames of codes plain and flip, where a level may last for any number of bits"""

from collections import Counter

from ends import MOST, Loose
from timed import STRAY, Frame, fit


def inside(talk):
    """units a longest rest within a frame may have"""
    u = talk.unit
    marks = Counter(round(m / u) for m in talk.marks)
    near = sorted(s / u for s in talk.spaces if s < 40 * u)
    rests = Counter(map(round, near))
    whole = Counter(round(x) for x in near if abs(x - round(x)) < 0.3)      # a pause between frames is no multiple of a unit
    longest = max(k for k, v in marks.items() if v > 1 or k < 4)
    out = [longest, longest + 1]
    out += [n for n, v in rests.items() if n <= 20 and v > (5 if n <= longest else 15) and whole[n] >= 0.92 * v][-1:]
    out += [n for n in range(2, longest) if rests[n] > 7 and rests[n + 1] < 0.2 * rests[n]][-1:]       # stuffed bits end a run
    for a, b in zip(near, near[1:]):        # no rest is a little longer, so all of these belong to frames
        if a > longest + 0.5 and b > 1.3 * a + 1:
            out.append(round(a))
            break
    return sorted(set(out))


def cuts(talk):
    """frames for each longest rest worth a try, best ones first, all frames should start alike"""
    every = {}
    for n in inside(talk):
        frames = cut(talk, n)
        if len(frames) > 11:
            every[tuple((f.start, f.units) for f in frames)] = frames
    every = list(every.values())
    head = max((common([f.bits for f in frames]) for frames in every), key=len, default="")
    good = [(2 * sum(f.bits.startswith(head) for f in frames) - len(frames), frames) for frames in every]
    good.sort(key=lambda g: -g[0])
    return [frames for n, frames in good if 2 * n > good[0][0]][:2]


class Sums:
    """fits lines through any stretch of edges at once"""

    def __init__(self, times, places, unit):
        self.sums = [(0, 0, 0, 0, 0)]
        for t, p in zip(times, places):
            t = (t - times[0]) / unit - p       # what a clock is off, in units
            a, b, c, d, e = self.sums[-1]
            self.sums.append((a + t, b + p, c + t * t, d + p * p, e + t * p))

    def miss(self, i, j, pace=None):
        """squares of what edges i to j stray from a best line, or from one with this pace"""
        t, p, tt, pp, tp = (b - a for a, b in zip(self.sums[i], self.sums[j]))
        n = j - i
        tt, pp, tp = tt - t * t / n, pp - p * p / n, tp - t * p / n
        if pace is None:
            return tt - tp * tp / pp if pp > 0 else 0
        return tt - 2 * pace * tp + pace * pace * pp


def halves(times, places, unit, paces):
    """looks for a place where an answer follows its request, returns how much better two lines are, and an edge or None"""
    n, sums = len(times), Sums(times, places, unit)
    ask, say = paces or (None, None)
    whole = sums.miss(0, n)
    ways = sorted((sums.miss(0, i, ask) + sums.miss(i, n, say), i) for i in range(4, n - 3, 2) if times[i] - times[i - 1] > 0.8 * unit)
    if not ways:
        return 0, None
    clear = len(ways) == 1 or ways[1][0] - ways[0][0] > 0.05
    return whole - ways[0][0], ways[0][1] if clear else None


def cut(talk, most):
    """frames with a rest of at most `most` units inside, bits are levels, 1 where a line is not at rest"""
    rows, u = [], talk.unit
    for d, w, times, after in talk.bursts(most + 0.5):
        places, p = [0], 0
        for a, b in zip(times, times[1:]):
            p += max(1, round((b - a) / u))
            places.append(p)
        rows.append((d, w, times, places, after))
    parts = [[(0, len(row[2]))] for row in rows]
    if len(talk.roles.data) == 1:           # an answer may follow its request so soon, that both look like one frame
        parts = split(rows, u)
    out = []
    for (d, w, times, places, after), some in zip(rows, parts):
        for a, b in some:
            got = fit(times[a:b], places[a:b])
            if got and got[2] < STRAY + 40 / u:
                start = got[0] + got[1] * places[a]
                out.append(Frame(d, w, start, got[1], places[b - 1] - places[a], drawn(places[a:b]), MOST, times[b] if b < len(times) else after))
    return out


def drawn(places):
    """a level for each unit"""
    return "".join(str(1 - i % 2) * (b - a) for i, (a, b) in enumerate(zip(places, places[1:])))


def split(rows, u):
    """edges of each frame, two frames where a line at one pace does not go through all edges"""
    units = [], []
    for _, _, times, places, _ in rows:
        gain, i = halves(times, places, u, None)
        if gain > 0.15 and i and i > 9 and len(times) - i > 9:
            for part, side in ((slice(0, i), 0), (slice(i, None), 1)):
                f = fit(times[part], places[part])
                units[side].append((f[1] / u - 1, places[part][-1] - places[part][0]))
    paces, out = None, []
    if len(units[0]) > 3:
        paces = [sum(x * n * n for x, n in side) / sum(n * n for _, n in side) for side in units]
    for _, _, times, places, _ in rows:
        parts = [(0, len(times))]
        if paces:
            gain, i = halves(times, places, u, paces)
            if gain > 0.08:
                parts = [(0, i), (i, len(times))] if i else []
        out.append(parts)
    head = common([drawn(row[3][a:b]) for row, parts in zip(rows, out) for a, b in parts])
    asks = [row[3][parts[0][1] - 1] for row, parts in zip(rows, out) if len(parts) == 2]
    if len(head) > 9 or len(head) > 5 and len(asks) > 5:    # both start alike, which shows where an answer starts
        for n, (_, _, times, places, _) in enumerate(rows):
            if len(out[n]) != 2:
                bits = drawn(places)
                at = [i for i in range(2, len(times) - 1, 2) if places[i - 1] >= len(head) and bits.startswith(head, places[i])]
                if len(asks) > 5:
                    at = [i for i in at if min(asks) - 2 < places[i - 1] < max(asks) + 2]
                if len(at) == 1:
                    out[n] = [(0, at[0]), (at[0], len(times))]
    return out
