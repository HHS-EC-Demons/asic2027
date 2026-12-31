#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""frames of codes plain and flip, where a level may last for any number of bits"""

from collections import Counter
from functools import lru_cache

from ends import MOST, Loose
from timed import STRAY, Frame, fit
from turns import chains


def inside(talk):
    """units a longest rest within a frame may have"""
    u = talk.unit
    marks = Counter(round(m / u) for m in talk.marks)
    near = sorted(s / u for s in talk.spaces if s < 40 * u)
    rests = Counter(map(round, near))
    whole = Counter(round(x) for x in near if abs(x - round(x)) < 0.25)
    longest = max(k for k, v in marks.items() if v > 1 or k < 4)
    out = [longest, longest + 1]        # a pause between frames is no multiple of a unit, so half of these would be whole
    out += [n for n, v in sorted(rests.items()) if 2 * whole[n] - v > 3 * v ** 0.5 + (0 if n <= longest else 3)][-1:]
    best, more, every = (0, 0, 0), 0, 0
    for n in range(longest + 1, 40):    # a few of each length tell as much as many of one
        more, every = more + 2 * whole[n] - rests[n], every + rests[n]
        if more - best[0] > 3 * (every - best[1]) ** 0.5 + 3:
            best = more, every, n
    out += [best[2]] * (best[2] > 0)
    out += [n for n in range(2, longest) if rests[n] > 7 and rests[n + 1] < 0.2 * rests[n]][-1:]       # stuffed bits end a run
    for a, b in zip(near, near[1:] + [40]):     # no rest is a little longer, so all of these belong to frames
        if a > longest + 0.5 and b > 1.3 * a + 1:
            out.append(round(a))
            break
    return sorted(set(out))


def cuts(talk):
    """frames for each longest rest worth a try, best ones first, all frames should start alike"""
    every, likely = {}, inside(talk)
    for n in likely + [n for n in range(likely[0] + 2, likely[0] + 7) if n not in likely]:
        frames = cut(talk, n)
        head = common([filled(f.bits) for f in frames])[:64]
        if n not in likely and len(head) < 6:       # a short lead tells nothing about a cut
            continue
        odd = stubs(talk, frames, 2 * n + 1)
        if len(head) > 5:               # what starts in another way belongs to a frame before it
            odd |= {f.first for f in frames if not filled(f.bits).startswith(head)}
        frames = cut(talk, n, odd) if odd else frames
        if len(frames) > 11:
            every[tuple((f.start, f.units) for f in frames)] = frames
    good = []
    for frames in every.values():
        head = common([filled(f.bits) for f in frames])[:64]
        good.append(((2 * sum(filled(f.bits).startswith(head) for f in frames) / len(frames) - 1) * len(head) * len(frames) ** 0.5, frames))
    good.sort(key=lambda g: -g[0])
    return [frames for n, frames in good if 2 * n > good[0][0]][:3]


def stubs(talk, frames, most):
    """first edges behind a frame far shorter than others, as a lead and zeros behind it make one longer rest"""
    if not frames:
        return set()
    usual = sorted(f.units for f in frames)[len(frames) // 8]
    head = common([filled(f.bits) for f in frames], len(frames) // 4)
    return {b.first for row in chains(frames) for a, b in zip(row, row[1:])
            if a.wire == b.wire and b.start - a.end < (most + 0.5) * talk.unit
            and (3 * a.units < usual or len(head) > 5 and a.units <= len(head) and not filled(b.bits).startswith(head))}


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


def cut(talk, most, joined=()):
    """frames with a rest of at most `most` units inside, bits are levels, 1 where a line is not at rest"""
    rows, u = [], talk.unit
    for d, w, times, after in talk.bursts(most + 0.5, joined):
        places, p = [0], 0
        for a, b in zip(times, times[1:]):
            p += max(1, round((b - a) / u))
            places.append(p)
        rows.append((d, w, times, places, after))
    parts = [[(0, len(row[2]))] for row in rows]
    if len(talk.roles.data) == 1:           # an answer may follow its request so soon, and then both look like one frame
        parts = split(rows, u)
    out = []
    for (d, w, times, places, after), some in zip(rows, parts):
        for a, b in some:
            got = fit(times[a:b], places[a:b])
            if got and got[2] < STRAY + 40 / u:
                start = got[0] + got[1] * places[a]
                out.append(Frame(d, w, start, got[1], places[b - 1] - places[a], drawn(places[a:b]), MOST, times[b] if b < len(times) else after))
                out[-1].first = times[a]
    return out


def filled(bits, n=64):
    """levels of a frame up to a length, a line rests behind it"""
    return bits + "0" * (n - len(bits))


def drawn(places):
    """a level for each unit"""
    return "".join(str(1 - i % 2) * (b - a) for i, (a, b) in enumerate(zip(places, places[1:])))


def split(rows, u):
    """edges of each frame, two frames where a line at one pace does not go through all edges"""
    units = [], []
    for _, _, times, places, _ in rows:
        gain, i = halves(times, places, u, None)
        if gain > 0.15 and i and i > 5 and len(times) - i > 5:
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
        more = {}
        for n, (_, _, times, places, _) in enumerate(rows):
            if len(out[n]) != 2:
                bits = drawn(places)
                at = [i for i in range(2, len(times) - 1, 2) if places[i - 1] >= len(head) and bits.startswith(head, places[i])]
                if len(asks) > 5:
                    at = [i for i in at if min(asks) - 2 < places[i - 1] < max(asks) + 2]
                if len(at) == 1:
                    more[n] = [(0, at[0]), (at[0], len(times))]
        chance = sum(row[3][-1] for row in rows) / 2 ** len(head)       # words of an answer may look like a head now and then
        if len(more) > max(2 + 2 * chance, len(rows) / 40):
            for n in more:
                out[n] = more[n]
    left = {n: drawn(row[3]) for n, (row, parts) in enumerate(zip(rows, out)) if len(parts) != 2}
    alone = Counter(drawn(row[3][a:b]) for row, parts in zip(rows, out) for a, b in parts)
    for answer, some in alone.most_common(2):       # an answer which never changes shows where it starts
        if some < max(6, len(rows) / 8):
            break
        ends = {n for n, bits in left.items() if bits.endswith("0" + answer)}
        others = sorted(len(bits) for n, bits in left.items() if n not in ends) or [len(answer)]
        ends = [n for n in ends if len(left[n]) > others[len(others) * 19 // 20]]
        if len(ends) > 2 + len(rows) * 4 / 2 ** len(answer):
            for n in ends:
                i = rows[n][3].index(len(left[n]) - len(answer))
                out[n] = [(0, i), (i, len(rows[n][3]))]
            break
    return like(rows, out, u)


def like(rows, out, u):
    """splits what looks like two frames of one length each, as others which were split by speed or by a long wait show both lengths"""
    two = [(row[3][parts[0][1] - 1], row[3][-1] - row[3][parts[1][0]]) for row, parts in zip(rows, out) if len(parts) == 2]
    left = [n for n, parts in enumerate(out) if len(parts) != 2]
    groups = [two]
    if len(two) < 6 and len(left) > 7:
        sizes = sorted(rows[n][3][-1] for n in left)
        few = len(sizes) // 8
        spans = [(sizes[few], sizes[-1 - few])] + [(b, sizes[-1]) for a, b in zip(sizes[few:], sizes[few + 1:]) if b > 1.4 * a > 14]
        groups = [[(a[3][-1], b[3][-1]) for a, b in zip(rows, rows[1:]) if a[:2] == b[:2] and low - 2 <= (b[2][0] - a[2][0]) / u + b[3][-1] <= high + 2]
                  for low, high in spans]
    for two in groups:
        more = len(two) > 1 and apart(rows, left, two)
        for n in more or ():
            out[n] = more[n]
        if more:
            break
    return out


def apart(rows, left, two):
    """cuts frames which are as long as two others with a wait between, None if this holds for few or if lengths of these others differ a lot"""
    (a, b), (c, d) = (((x := sorted(side))[len(x) // 16], x[-1 - len(x) // 16]) for side in zip(*two))
    if b - a > 9 or d - c > 9:          # with a count nobody knows where a request ends
        return None
    long, more = 0, {}
    for n in left:
        _, _, times, places, _ = rows[n]
        if places[-1] < max(b, d) + 2:
            continue
        long += 1
        at = sorted((places[i - 1] - places[i], i) for i in range(2, len(times) - 1, 2)
                    if a - 6 <= places[i - 1] <= b + 1 and c - 6 <= places[-1] - places[i] <= d + 1)
        if at and (len(at) == 1 or at[0][0] < at[1][0] - 1):    # a wait is longer than other rests
            more[n] = [(0, at[0][1]), (at[0][1], len(times))]
    return more if len(more) > 0.6 * long else None


def longest(rows, start, same):
    """bits of a longest run behind a lead in each row, shortest first, runs of zeros only unless `same`"""
    out = []
    for row in rows:
        most, run, last = 0, 0, ""
        for b in row[start:]:
            run, last = run + 1 if b == last else 1, b
            if run > most and (same or b == "0"):
                most = run
        out.append(most)
    return sorted(out)


def taken(bits, start, most, same):
    """data bits behind a lead without stuffed ones, a run at an end and its bit, or None if a stuffed bit is missing"""
    out, run, last, i = [], 0, "", start
    while i < len(bits):
        b = bits[i]
        i += 1
        run, last = run + 1 if b == last else 1, b
        out.append(b)
        if run == most and (same or b == "0"):
            if i == len(bits):
                return "".join(out), run, last
            if bits[i] == b:
                return None
            run, last = 1, bits[i]
            i += 1
    return "".join(out), run, last


@lru_cache(maxsize=None)
def loose(bits, start, most, same):
    """a frame as `Loose`, `same` for code plain with levels as bits, otherwise bits are 1 where a level flips"""
    if same:
        got = taken(bits, start, most, True) if most else (bits[start:], 0, "")
        if not got:
            return None
        data, run, last = got
        if not most:
            return Loose([(data, MOST)])
        if run == most:                     # a stuffed bit follows and looks like rest
            run, last = 1, "0"
        return Loose([(data, most - 1 - (run if last == "0" else 0))])
    back = bits.count("1") & 1 == 0         # a frame within its lead is back at rest and has no edge at its end
    if not most:
        return Loose([(bits[start:], MOST)] if back else [(bits[start:], 0), (bits[start:] + "1", MOST)])
    got = taken(bits, start, most, False)
    if got and back:
        return Loose([(got[0], most - 1 - (got[1] if got[2] == "0" else 0))])
    more = taken(bits + "1", start, most, False)
    if not got or not more:
        return None
    ways = [(more[0], most - 1)]
    if not (got[1] == most and got[2] == "0"):
        ways.insert(0, (got[0], 0))         # an edge back to rest is no bit
    return Loose(ways)


@lru_cache(maxsize=None)
def flips(levels):
    """1 where a level differs from one before it"""
    return "".join("1" if a != b else "0" for a, b in zip("0" + levels, levels))


def common(rows, lost=None):
    """bits all of these start with, up to a few which do not"""
    left, head = rows, ""
    lost, few = len(rows) // 12 if lost is None else lost, len(rows) // 40 + 1
    while True:
        n = len(head)
        ones = sum(r[n:n + 1] == "1" for r in left)
        b = "1" if 2 * ones > len(left) else "0"
        same = [r for r in left if r[n:n + 1] == b]
        if len(same) < max(len(rows) - lost, 1) or n > 7 and len(left) - len(same) > few:   # odd frames differ in many places
            return head
        left, head = same, head + b


def places(rows, start, same, most):
    """at how many places of a frame a run of `most` bits ends, by chance a longest run comes at few

    a longer run at rest would have cut a frame in two, so runs at another level count twice, and one word may come at many places"""
    out, near = (set(), set()), (set(), set())
    for row in rows:
        run, last, level = 0, "", row[:start].count("1") & 1
        for i in range(start, len(row)):
            run, last = run + 1 if row[i] == last else 1, row[i]
            level = int(last) if same else level ^ int(last)
            if run == most and (same or last == "0"):
                out[level].add(i)
                near[level].add(row[max(i - most - 2, 0):i + 5])
    return min(min(len(x[0] | x[1]), 2 * len(x[1]) + 1) for x in (out, near))


def stuffings(head, rows, same):
    """a length of a lead and how many bits a stuffed one follows, 0 for none, likely ones first

    stuffing counts from an end of a lead, so a last run of it may belong to data"""
    sizes = sorted(len(r) for r in rows if len(r) >= len(head)) or sorted(map(len, rows)) or [0]      # a frame may be little more than a lead
    n = min(len(head), 64, max(sizes[len(sizes) // 4] - 3, 1))
    if n < 1:
        return []
    ends = []
    for start in dict.fromkeys([min(len(head), 64), n]):        # last bits of a frame may look like rest, so some frames seem short
        ends.append(start)
        while (same or head[start - 1] == "0") and ends[-1] > 1 and head[ends[-1] - 1] == head[start - 1]:
            ends.append(ends[-1] - 1)
    out, odd = [], False
    for start in ends:
        runs = longest(rows, start, same)
        k, less = runs[-1], runs[-1 - len(rows) // 25]
        if 2 <= k <= 16:
            out.append((places(rows, start, same, k), start, k))
        if 2 <= less < k:               # two frames may look like one, a bit of noise is no reason either
            got, end, more = places(rows, start, same, less), runs.count(less), sum(r > less for r in runs)
            if got > 16 and got > 3 * places(rows, start, same, less + 1) and end - more > 3 * (end + more) ** 0.5:     # by chance half of all runs go on
                out.append((got, start, less))
                odd = True
    sure = max((p for p, _, _ in out), default=0)
    out.sort(key=lambda o: (-o[0] - 3 * (o[1] == ends[0]), -o[1]))      # a bit or two more fit by chance, and most leads end where bits begin to move
    got = [(start, k) for p, start, k in out if 3 * p + 3 > sure]
    short = sorted(map(len, rows))[len(rows) // 8]
    bare = [(max(short - 1, 1) if short < n else n, 0)]         # an answer may end within what all frames have in common
    return got if sure > 16 and not odd else bare + got if sure < 4 else got + bare


def length(bits, most, same, zero):
    """bits on a wire behind a lead with stuffed ones"""
    run, last, n = 0, "", 0
    for b in bits:
        run, last, n = run + 1 if b == last else 1, b, n + 1
        if run == most and (same or b == zero):
            run, last, n = 1, "0" if b == "1" else "1", n + 1
    return n
