#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds how long frames are if their last bits look like rest"""

from rule import WIDE

MOST = 80               # bits which may stay unseen at an end of a frame
FLIP = str.maketrans("01", "10")


class Loose:
    """a frame with bits known for sure and some more which look like rest, in one or two ways"""

    def __init__(self, ways):
        self.ways = ways                # known bits, how many more may follow
        self.least = min(len(b) for b, _ in ways)
        self.most = max(len(b) + room for b, room in ways)
        self.text = max((b for b, _ in ways), key=len)

    def turned(self):
        return Loose([(bits.translate(FLIP), room) for bits, room in self.ways])

    def of(self, n, fill):
        for bits, room in self.ways:
            if len(bits) <= n <= len(bits) + room:
                return bits + fill * (n - len(bits))
        return None

    def may(self, n):
        return any(len(bits) <= n <= len(bits) + room for bits, room in self.ways)


def alike(frames, lost):
    """one length for all but a few, how many bits stay unseen on average, and which frames do not suit"""
    sizes = sorted((f.least for f in frames), reverse=True)
    for n in range(sizes[lost], sizes[0] + 8):
        bad = {i for i, f in enumerate(frames) if not f.may(n)}
        if len(bad) <= lost:
            return (n, 0), sum(n - f.least for i, f in enumerate(frames) if i not in bad) / len(frames), bad
    return None, 1e9, set()


def grown(frames, counts, few, most, lost):
    """a base and so many bits for each word"""
    best = None, 1e9, set()
    for each in range(few, most + 1):
        bases = sorted([f.least - each * c for f, c in zip(frames, counts)], reverse=True)
        tops = sorted([f.most - each * c for f, c in zip(frames, counts)])
        if bases[lost] > tops[lost]:
            continue
        for base in dict.fromkeys(bases[:lost + 1]):
            slack = sum(max(base - b, 0) for b in bases) / len(frames)
            if slack >= best[1]:
                continue
            bad = {i for i, (f, c) in enumerate(zip(frames, counts)) if not f.may(base + each * c)}
            if len(bad) <= lost:
                best = (base, each), slack, bad
    return best
