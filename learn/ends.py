#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds how long frames are if their last bits look like rest"""

from collections import Counter
from itertools import groupby, product
from operator import mul

from rule import WIDE

MOST = 80               # bits which may stay unseen at an end of a frame
LONG = 14               # so many more than usual do not come by chance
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


def grown(frames, shares, counts, few, most, lost, ways=2):
    """a base and so many bits for each word, up to `ways` nearly as good ones if frames have only two or three lengths"""
    best, n = {}, sum(shares)
    longest, shortest = {}, {}          # of all frames with one count, as only the outermost matter
    for f, w, c in zip(frames, shares, counts):
        longest.setdefault(c, []).append((f.least, w))
        shortest.setdefault(c, []).append(f.most)
    longest = [(c, x, w) for c, some in longest.items() for x, w in sorted(some)[-lost - 1:]]
    shortest = [(c, x) for c, some in shortest.items() for x in sorted(some)[:lost + 1]]
    every, words = sum(f.least * w for f, w in zip(frames, shares)), sum(map(mul, counts, shares))
    least = 1e9
    for each in range(few, most + 1):
        bases = sorted([(x - each * c, w) for c, x, w in longest])[:-lost - 2:-1]
        if bases[-1][0] > sorted([x - each * c for c, x in shortest])[:lost + 1][-1]:
            continue
        for base in dict.fromkeys(b for b, _ in bases):
            slack = base + (each * words - every + sum((b - base) * w for b, w in bases if b > base)) / n
            if slack >= (min(least + 1.5, best.get(each, (0, 1e9))[1]) if len(set(counts)) < 4 else least):
                continue
            bad = {i for i, (f, c) in enumerate(zip(frames, counts)) if not f.may(base + each * c)}
            if len(bad) <= lost:
                best[each] = (base, each), slack, bad
                least = min(least, slack)
    return sorted(best.values(), key=lambda b: b[1])[:ways if len(set(counts)) < 4 else 1] or [(None, 1e9, set())]


def broken(sides, counts, sizes, keep):
    """a few frames which seem to end at rest far longer than chance allows, as a long rest inside looked like an end"""
    odd = set()
    for some, (base, each) in zip(sides, sizes):
        rests = {i: base + each * counts[i] - some[i].least for i in keep}
        usual = sorted(rests.values())[len(rests) // 2]
        odd |= {i for i, rest in rests.items() if rest > usual + LONG}
    return odd if len(odd) <= len(keep) // 25 else set()


def lengths(asks, says, low, fill):
    """yields rows of requests and answers with all their bits, and which exchanges these are, likely ones first"""
    sides = [asks] + ([says] if says else [])
    out, fields = [], None
    for late in product(*[(False, True) if any(len(f.ways) > 1 for f in s) else (False,) for s in sides]):
        some = [[f.late() for f in s] if one else s for s, one in zip(sides, late)]     # a check may always end a line at rest
        got = []
        for lost in (0, len(asks) // 12):       # now and then two frames looked like one
            flat = [alike(s, lost) for s in some]
            if all(n for n, _, _ in flat):
                bad = set().union(*[b for _, _, b in flat])
                got.append((sum(s for _, s, _ in flat) + 4 * len(bad) / len(asks), [0] * len(asks), [n for n, _, _ in flat], bad, None))
                if got[-1][0] < 1.6 * len(sides):
                    break
            got += counted(some, flat, low, lost, fill, fields)
            if got and min(o[0] for o in got) < 4 * len(sides):
                break
        if fields is None:
            fields = [o[4] for o in got if o[4]]        # a count stands at one place in all of these
        out += [(o[0] + sum(late) / 100, *o[1:4], some) for o in got]
    out.sort(key=lambda o: o[0])
    seen = []
    for _, counts, sizes, bad, some in out:
        keep = [i for i in range(len(asks)) if i not in bad]
        odd = broken(some, counts, sizes, keep)
        keep = [i for i in keep if i not in odd]
        rows = [[s[i].of(base + each * counts[i], fill) for i in keep] for s, (base, each) in zip(some, sizes)]
        if rows not in seen:
            seen.append(rows)
            yield rows, keep
        if len(seen) == 3 + len(out) // 4:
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
    n = flat[0][0][0] if flat[0][0] else min(min(f.most for f in asks), min(f.least for f in asks) + 8)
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
            ways = []
            for s, part, (one, plain, odd) in zip(sides, parts, flat):
                d = s[j].least - s[top].least
                over = 12 if s[top].least > 7 else 24       # a frame without words may be nearly all rest
                ways.append(grown(s, part, counts, max(0, -(-(d - over) // up)), min(WIDE + 1, max(0, (d + 12) // up)), lost, 4 - len(sides)))
                got, more, _ = ways[-1][0]
                if one and plain <= more + (0.5 if got and got[1] > 2 else 2.5):   # words of a bit or two are chance
                    ways[-1] = [(one, plain, odd)]
            for some in product(*ways):
                sizes, slack, bad = [got for got, _, _ in some], sum(more for _, more, _ in some), set().union(*[odd for _, _, odd in some])
                if all(sizes) and slack < 3 * len(sides) and any(each for _, each in sizes):
                    out.append((slack + 0.5 + bits / 1000 + 4 * len(bad) / len(asks), counts, sizes, bad, (bits, at)))
    return out
