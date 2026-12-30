#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds how long frames are if their last bits look like rest"""

from collections import Counter
from itertools import groupby, product
from operator import mul

from rule import WIDE

MOST = 80               # bits which may stay unseen at an end of a frame
FLIP = str.maketrans("01", "10")


class Loose:
    """a frame with bits known for sure and some more which look like rest, in one or two ways"""

    def __init__(self, ways):
        self.ways = ways                # known bits, how many more may follow
        self.spans = [(len(b), len(b) + room) for b, room in ways]
        self.least = min(len(b) for b, _ in ways)
        self.most = max(len(b) + room for b, room in ways)
        self.text = max((b for b, _ in ways), key=len)

    def late(self):
        """a frame whose last edge is a bit, not only a way back to rest"""
        return Loose(self.ways[-1:])

    def turned(self):
        return Loose([(bits.translate(FLIP), room) for bits, room in self.ways])

    def of(self, n, fill):
        for bits, room in self.ways:
            if len(bits) <= n <= len(bits) + room:
                return bits + fill * (n - len(bits))
        return None

    def spare(self, n):
        """how many bits may follow n bits and still look like rest"""
        return max((b - n for a, b in self.spans if a <= n <= b), default=0)

    def may(self, n):
        for a, b in self.spans:
            if a <= n <= b:
                return True
        return False


def weights(frames):
    """how much each frame counts, as frames which read alike tell a length only once"""
    seen = Counter(f.text for f in frames)
    return [1 / seen[f.text] for f in frames]


def alike(frames, lost):
    """one length for all but a few, how many bits stay unseen on average, and which frames do not suit"""
    sizes = sorted((f.least for f in frames), reverse=True)
    for n in range(sizes[min(lost, len(sizes) - 1)], sizes[0] + 8) if sizes else ():
        bad = {i for i, f in enumerate(frames) if not f.may(n)}
        if len(bad) <= lost:
            return (n, 0), sum(n - f.least for i, f in enumerate(frames) if i not in bad) / len(frames), bad
    return None, 1e9, set()


def grown(frames, shares, counts, few, most, lost):
    """a base and so many bits for each word"""
    best, n = (None, 1e9, set()), sum(shares)
    longest, shortest = {}, {}          # of all frames with one count, as only the outermost matter
    for f, w, c in zip(frames, shares, counts):
        longest.setdefault(c, []).append((f.least, w))
        shortest.setdefault(c, []).append(f.most)
    longest = [(c, x, w) for c, some in longest.items() for x, w in sorted(some)[-lost - 1:]]
    shortest = [(c, x) for c, some in shortest.items() for x in sorted(some)[:lost + 1]]
    every, words = sum(f.least * w for f, w in zip(frames, shares)), sum(map(mul, counts, shares))
    for each in range(few, most + 1):
        bases = sorted([(x - each * c, w) for c, x, w in longest])[:-lost - 2:-1]
        if bases[-1][0] > sorted([x - each * c for c, x in shortest])[:lost + 1][-1]:
            continue
        for base in dict.fromkeys(b for b, _ in bases):
            slack = base + (each * words - every + sum((b - base) * w for b, w in bases if b > base)) / n
            if slack >= best[1]:
                continue
            bad = {i for i, (f, c) in enumerate(zip(frames, counts)) if not f.may(base + each * c)}
            if len(bad) <= lost:
                best = (base, each), slack, bad
    return best


def lengths(asks, says, low, fill):
    """yields rows of requests and answers with all their bits, and which exchanges these are, likely ones first"""
    sides = [asks] + ([says] if says else [])
    for lost in (0, len(asks) // 12):       # now and then two frames looked like one
        flat = [alike(s, lost) for s in sides]
        out = []
        if all(got for got, _, _ in flat):
            out.append((sum(s for _, s, _ in flat), [0] * len(asks), [got for got, _, _ in flat], set().union(*[b for _, _, b in flat])))
        if not out or out[0][0] > 1.6 * len(sides):
            out += counted(sides, flat, low, lost, fill)
        if out:
            break
    out.sort(key=lambda o: o[0])
    seen = []
    for _, counts, sizes, bad in out:
        keep = [i for i in range(len(asks)) if i not in bad]
        rows = [[s[i].of(base + each * counts[i], fill) for i in keep] for s, (base, each) in zip(sides, sizes)]
        if rows not in seen:
            seen.append(rows)
            yield rows, keep
        if len(seen) == 3:
            return


def far(totals, counts, i, each, lost):
    """do more than a few frames have lengths which are nowhere near what a count tells"""
    n = 0
    for t, c in zip(totals, counts):
        if abs(t - totals[i] - (c - counts[i]) * each) > 40:
            n += 1
            if n > lost:
                return True
    return False


def counted(sides, flat, low, lost, fill, fields=None):
    """counts which tell how long frames are, `fields` are bits and places worth a try, all if None"""
    asks = sides[0]
    order = sorted(range(len(asks)), key=lambda e: sum(s[e].least for s in sides))
    n = flat[0][0][0] if flat[0][0] else min(f.least for f in asks)
    i, j = order[len(order) // 8], order[-1 - lost]     # a few frames may have lost their end
    rows = [(f.text + fill * MOST)[:n] for f in asks]           # a last bit of a count may look like rest
    rows = [int(r[::-1] if low else r, 2) if n else 0 for r in rows]
    totals = [sum(s[e].least for s in sides) for e in range(len(asks))]
    usual = order[lost:len(order) - lost]
    mean = sum(totals[e] for e in usual) / len(usual)
    apart = [0.0] * len(asks)           # how far lengths are from a mean, without odd frames
    for e in usual:
        apart[e] = totals[e] - mean
    stray = sum(x * x for x in apart)
    ups = totals[j] - totals[i]
    parts = [weights(s) for s in sides]
    out = []
    for bits, places in groupby(fields, lambda f: f[0]) if fields is not None else ((b, [(b, at) for at in range(n - b + 1)]) for b in range(1, 9)):
        mask = (1 << bits) - 1
        for _, at in places:
            shift = at if low else n - at - bits
            if shift < 0:
                continue
            up = (rows[j] >> shift & mask) - (rows[i] >> shift & mask)
            if up <= 0 or (ups - 16) / up > 2 * WIDE + 2 or (ups + 16) / up < 1:
                continue
            counts = [r >> shift & mask for r in rows]
            if counts.count(counts[len(counts) // 2]) > 0.95 * len(counts):     # a few odd frames are no count
                continue
            both = sum(map(mul, counts, apart))         # lengths have to go with a count
            if both <= 0 or both * both < 0.15 * stray * (sum(map(mul, counts, counts)) - sum(counts) ** 2 / len(counts)):
                continue
            some = [e for e, c in enumerate(counts) if c == counts[i] and totals[e] <= totals[j]]
            top = max(some, key=lambda e: totals[e])        # least of a frame stays unseen here
            if far(totals, counts, top, (totals[j] - totals[top]) / up, lost):
                continue
            sizes, slack, bad = [], 0, set()
            for s, (one, plain, odd) in zip(sides, flat):
                d = s[j].least - s[top].least
                got, more, worse = grown(s, counts, max(0, -(-(d - 12) // up)), min(WIDE + 1, max(0, (d + 12) // up)), lost)
                if one and plain <= more + 0.5:
                    got, more, worse = one, plain, odd
                if not got:
                    break
                sizes.append(got)
                slack += more
                bad |= worse
            if len(sizes) == len(sides) and slack < 3 * len(sides) and any(each for _, each in sizes):
                out.append((slack + bits / 1000, counts, sizes, bad))
    return out
