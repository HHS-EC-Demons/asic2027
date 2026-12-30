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
