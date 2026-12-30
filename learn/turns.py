#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells which frame is a request and which one is its answer"""

from bisect import bisect_right
from math import comb

from rule import Unknown

CLK = 60e6


def middle(values):
    return sorted(values)[len(values) // 2]


def chains(frames):
    """frames which follow each other without a lost one"""
    out = []
    for f in sorted(frames, key=lambda f: (f.window.start, f.start)):
        last = out[-1][-1] if out else None
        if last and last.window is f.window and abs(last.after - f.start) < 2.5 * f.unit:
            out[-1].append(f)
        else:
            out.append([f])
    return out


def framed(roles, frames):
    """a select wire is active during one exchange, returns frames of each"""
    out = []
    for w in roles.windows:
        edges = w.wires[roles.select][1:]
        for (a, v), (b, _) in zip(edges, edges[1:]):
            if v == roles.active:
                inside = [f for f in frames if f.window is w and f.start > a - f.unit and f.end < b + f.unit]
                out.append((sorted(inside, key=lambda f: f.start), a, b))
    return out


def next_edges(roles, frames):
    """clock of a next change on any data wire behind each frame"""
    for f in frames:
        if len(roles.data) == 2:
            other = roles.data[f.wire == roles.data[0]]
            later = [t for t, _ in f.window.wires[other][1:] if t > f.end - f.unit]
            f.after = min([f.after] + later[:1])


def shares(roles, frames):
    """ways to share frames out, each a list of requests with their answers, None for no answer, likely ones first"""
    if len(frames) < 6:
        raise Unknown(f"only {len(frames)} frames were heard as a whole")
    next_edges(roles, frames)
    if roles.select is not None:
        groups = [g for g, _, _ in framed(roles, frames)]
        two = [g for g in groups if len(g) == 2]
        if len(two) >= 0.5 * sum(map(bool, groups)):
            first = [g[0].wire for g in two]
            if len(roles.data) == 2:
                ask = max(set(first), key=first.count)
                two = [g for g in two if g[0].wire == ask != g[1].wire]
            return [[(q, a) for q, a in two]]
        return [[(g[0], None) for g in groups if len(g) == 1]]
    rows = chains(frames)
    if len(roles.data) == 2:
        ways = []
        for ask in roles.data:
            pairs = [(q, a) for row in rows for q, a in zip(row, row[1:]) if q.wire == ask != a.wire]
            if len(pairs) > 3:
                ways.append((max(a.start - q.end for q, a in pairs), pairs))
        return [pairs for _, pairs in sorted(ways, key=lambda w: w[0])]
    out, seen = [], []
    for way in [way for some in (rows, unglued(rows)) if some for way in alternate(some)]:
        ids = [(id(q), id(a)) for q, a in way]
        if len(way) > 3 and ids not in seen:
            seen.append(ids)
            out.append(way)
    out.sort(key=longest)               # a pause between exchanges is longer now and then
    return out if out and take_turns(rows) else out + [[(f, None) for f in sorted(frames, key=lambda f: f.start)]]


def longest(way):
    """how long most answers take at most, in units"""
    rests = sorted((a.start - q.end) / q.unit for q, a in way)
    return rests[len(rests) * 9 // 10]


def unglued(rows):
    """rows cut at frames which look like a request and its answer in one, as these would swap both behind it, None without such frames"""
    sizes = sorted(f.units for row in rows for f in row)
    low, high = sizes[len(sizes) // 10], sizes[-1 - len(sizes) // 8]
    out = []
    for row in rows:
        out.append([])
        for f in row:
            if f.units > max(2 * low + 1, high + low / 2):
                out.append([])
            else:
                out[-1].append(f)
    out = [row for row in out if len(row) > 1]
    return out if len(out) != len(rows) and out else None


def take_turns(rows):
    """do frames take turns for sure, by rests in front of them or by speed"""
    chance = 1                          # rests of one kind may look like two kinds which take turns
    for rests in (r for r in waits(rows) if len(r) > 1):
        if not (max(rests[::2]) < min(rests[1::2]) or max(rests[1::2]) < min(rests[::2])):
            chance = 1
            break
        chance *= 2 / comb(len(rests), len(rests) // 2)
    if chance < 1e-5 or one_sided(rows)[0] < 1e-5:
        return True
    row = max(rows, key=len)
    if len(row) < 12:
        return False
    a, b = ([f.unit for f in row[k::2]] for k in (0, 1))
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    stray = sum(sum((x - m) ** 2 for x in s) / len(s) / (len(s) - 1) for s, m in ((a, ma), (b, mb)))
    return (ma - mb) ** 2 > 49 * stray + (0.0003 * ma) ** 2


def one_sided(rows):
    """how likely all longest rests of a row stand at even places only, or at odd ones only, if frames do not take turns

    returns pairs of frames as well, with these rests between two pairs, and within each pair"""
    chance, ways = 1, ([], [])
    for row, rests in zip(rows, waits(rows)):
        places = sorted(range(len(rests)), key=lambda i: -rests[i])
        same = next((n for n, i in enumerate(places) if (i ^ places[0]) & 1), len(places))
        chance /= 1 << max(same - 1, 0)
        for k, way in enumerate(ways if same > 4 else ()):
            way += list(zip(row, row[1:]))[places[0] + k + 1 & 1::2]
    return chance, ways


def alternate(rows):
    """requests and answers take turns on one wire"""
    chance, ways = one_sided(rows)
    if chance < 1e-5 and len(ways[0]) > sum(map(len, rows)) / 3:     # short rows do not tell which one comes first
        return list(ways)
    out = []
    sure = parted(waits(rows)) or 0
    got = by_rest(rows, sure or jump([r for some in waits(rows) for r in some], rows[0][0].unit))
    if got:
        out.append(got)
    limit = None if sure else parted([[f.units for f in row] for row in rows])
    turns = []                          # a longest rest stands in front of a request
    for row, rests in zip(rows, waits(rows)):
        turns.append((row, len(rests) > 2 and max(rests[::2]) > max(rests[1::2])))
    speeds = [[f.unit for row, late in turns for f in row[late + k::2] if f.units > 11] for k in (0, 1)]
    if limit is None and all(speeds):
        ask, say = map(middle, speeds)
        apart = abs(ask - say)
        if apart > 0.004 * ask:         # two clocks tell both sides apart
            pick = [(row, i) for row in rows for i in range(len(row) - 1)]
            for x, y in ((ask, say), (say, ask)):
                out.append([(row[i], row[i + 1]) for row, i in pick
                            if abs(row[i].unit - x) < apart / 2 and abs(row[i + 1].unit - y) < apart / 2])
            return out
    if limit is not None:               # frames of one side are longer
        next_to = [(a, b) for row in rows for a, b in zip(row, row[1:])]
        out += [[(a, b) for a, b in next_to if (a.units <= limit, b.units <= limit) == way] for way in ((False, True), (True, False))]
    if not sure or any((a <= sure) == (b <= sure) for some in waits(rows) for a, b in zip(some, some[1:])):
        out += [[(a, b) for row, late in turns for a, b in list(zip(row, row[1:]))[late ^ k::2]] for k in (0, 1)]
    return out


def parted(rows):
    """a limit which tells two kinds of numbers apart as these take turns in each row, None if there is none"""
    every = sorted(r for row in rows for r in row)
    pairs = [(a, b) for row in rows for a, b in zip(row, row[1:])]
    if len(pairs) < 6:
        return None
    limits = every[len(every) // 4:len(every) * 3 // 4 + 1:1 + len(every) // 100]
    wrong, limit = min((sum((a <= x) == (b <= x) for a, b in pairs), x) for x in limits)
    return None if wrong > 0.2 * len(pairs) else limit


def jump(rests, unit):
    """a limit with no rest near it, as a pause is far longer than a wait for an answer, 0 if there is none"""
    rests = sorted(rests)
    few = len(rests) // 8 + 1
    best = max(((b / max(a, unit), a) for a, b in zip(rests[few:], rests[few + 1:-few])), default=(0, 0))
    return best[1] + unit / 100 if best[0] > 2.5 else 0


def waits(rows):
    """rests between frames, for each row"""
    return [[b.start - a.end for a, b in zip(row, row[1:])] for row in rows]


def by_rest(rows, limit):
    """rests of two kinds take turns, those below a limit stand in front of an answer"""
    out = []
    for row, gone in zip(rows, waits(rows) if limit else ()):
        for i, r in enumerate(gone):
            if r <= limit and (i == 0 or gone[i - 1] > limit) and (i + 1 == len(gone) or gone[i + 1] > limit):
                out.append((row[i], row[i + 1]))
    return out


def again(rows, two, ask, say, known):
    """goes through all frames once more, now it is known how these look, returns pairs and how many frames do not suit

    `known` tells of some frames if these are requests, 0, or answers, 1"""
    pairs, odd = [], 0
    for row in rows:
        i = 0
        while i < len(row):
            v = ask(row[i]) if known.get(id(row[i])) != 1 else None
            if v is None:
                odd += known.get(id(row[i])) != 1
            elif not two:
                pairs.append((row[i], None))
            elif i + 1 < len(row) and known.get(id(row[i + 1])) != 0 and say(row[i + 1], v):
                pairs.append((row[i], row[i + 1]))
                i += 1
            i += 1
    return pairs, odd


def pace(frames):
    """clocks of a unit, long frames tell more"""
    return sum(f.unit * f.units ** 2 for f in frames) / sum(f.units ** 2 for f in frames)


def shortest(rests):
    """a shortest pause, where what is much shorter than usual was none, as long as this is rare"""
    rests = sorted(rests)
    return next(r for r in rests if r > 0.7 * rests[len(rests) // 16])


def quiet(rests):
    """bits which pass at least between two exchanges"""
    if not rests:
        return 16
    least = shortest(rests)
    more = 0.3 if least < 8 else min(0.3 + 0.03 * least, 1.3)       # edges stray, and a longer pause does no harm
    return max(1, int(least + more if len(rests) > 5 else min(least + 0.3, 48)))


class Numbers:
    """times of an exchange, `bit` holds units of a bit"""

    def __init__(self, roles, pairs, bit):
        asks, says = [q for q, _ in pairs], [a for _, a in pairs if a]
        ask = bit * pace(asks)
        say = bit * pace(says) if says else ask
        self.rate = round(2 * CLK / (ask + say))
        apart = abs(ask - say) / (ask + say) * 100 + 0.05
        self.error, self.least = max(0.1, apart if says else 1.05), max(0.1, apart - 0.06)      # in percent, and as little as we heard
        ends = {id(q): (a or q).end for q, a in pairs}
        starts = {id(q): q.start for q, _ in pairs}
        self.select = []
        if roles.select is not None:
            leads, lags = [], []
            for inside, on, off in framed(roles, asks + says):
                if inside and id(inside[0]) in starts:
                    q = inside[0]
                    leads.append((q.start - on) / ask)
                    lags.append((off - inside[-1].end) / ask)
                    starts[id(q)], ends[id(q)] = on, off
            if not leads:
                raise Unknown("a select wire never frames a whole exchange")
            lead, lag = (max(0, int(middle(x) + 0.7)) for x in (leads, lags))       # half a bit more is no harm
            self.select = [f"select  {'high' if roles.active else 'low'} {lead} {lag}"]
        rests, wires = [], roles.data if roles.select is None else [roles.select]
        stray = 0.7 * max(ask, pace(asks))      # units may be finer than what an edge strays
        for q, _ in pairs:              # until a next exchange starts, maybe one we did not hear as a whole
            end = ends[id(q)]
            later = [c for d in wires for c, _ in q.window.wires[d][bisect_right(q.window.wires[d], (end + stray, 1)):][:1]]
            rests += [(min(later) - end) / ask] if later else []
        self.gap = quiet(rests)
        self.short = shortest(rests) * ask * self.rate / CLK if rests else 0       # a shortest pause we heard, and how many could have been this short
        self.many = min(sum(r < 2 * shortest(rests) for r in rests), len(rests) / 2) if rests else 0     # a host may be slow at any time
        self.soon = self.first = self.late = self.last = self.safe = None
        if says:                        # an answer may come earlier and later than any we heard
            waits = [(a.start - q.end) / say for q, a in pairs]
            low, high = min(waits), max(waits)
            if high - low < 0.5:        # nobody hits a place so well with a clock of its own
                raise Unknown("an answer always comes after one time")
            more = (high - low) * 10 / len(waits) + 0.4
            self.first, self.last = int(low + 0.25), int(high + 0.8)
            self.soon = min(max(int(low > 0.7), int(low - more)), self.first)
            self.late = int(high + more) + 1
            self.low = low, low - 3 * (high - low) / len(waits)
            self.safe = 0.1 * low + 0.9 * high              # a last answer may look late since ends of long frames stray

    def fair(self, own, other):
        """how likely a next pause suits our controller, which rests `own` bits, and our device, which needs `other`

        a pause lasts up to twice as long as it has to be, so it may have to be shorter than all we heard"""
        def below(bits):
            return max(2 - self.short / max(bits, 0.1), 0) ** self.many if bits < self.short else 1

        return below(own + 0.2) * (1 - below(other + 0.1))

    @property
    def tight(self):
        """may an answer come earlier than we say"""
        return self.soon is not None and self.soon > self.low[1]

    @property
    def missed(self):
        """did an answer come earlier than we say"""
        return self.soon is not None and self.soon > self.low[0] + 0.3

    def lines(self):
        return [f"rate    {self.rate} {self.error:.2f}%", *self.select, f"gap     {self.gap}"]
