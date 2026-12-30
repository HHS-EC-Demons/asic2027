#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds rules in bits of many frames, which bits never change, which count words or check others, and what an answer holds

a row is a frame, a text of 0 and 1 in order of time, without a lead and without stuffed bits
a column is one place of all frames, a number whose bit e stands for frame e
"""

from functools import lru_cache
from itertools import islice
from math import log2

WIDE = 32               # most bits of a field
PLACES = 6              # bits of a place in memory, 64 words of 16 bits
ORPHAN = "an answer holds bits which follow from no part of its request"
PIECE = 16              # our fields hold no more bits than this if nothing speaks against a cut


class Unknown(Exception):
    """a part which these frames do not tell"""


def number(bits, low):
    return int(bits[::-1] if low else bits, 2) if bits else 0


def columns(rows, n):
    return list(kept(tuple(rows), n)) if rows else [0] * n


@lru_cache(512)
def kept(rows, n):
    """columns of frames, as many rules look at the same ones"""
    return [int("".join(bits), 2) for bits in islice(zip(*rows[::-1]), max(n, 0))]


def moving(side):
    """places of a head which change, also what by chance never did in so few frames, as bits around this do"""
    n, cols = len(set(side.rows)), columns(side.rows, side.head)
    out = [c not in (0, (1 << len(side.rows)) - 1) for c in cols]
    if n < 20:
        many = sum(out)
        for a, b in runs([i for i, x in enumerate(out) if not x]):
            if 0 < a and b < len(out) and many * 2 ** ((a - b) * (n - 1)) > 0.001:
                out[a:b] = [True] * (b - a)
    return out


# ---- how long a frame is ----
class Count:
    """a field of a request which tells how many words follow"""

    def __init__(self, at, bits, values, each, base):
        self.at, self.bits, self.values = at, bits, values
        self.each, self.base = each, base       # bits for each word and bits without words, of a request and of an answer


def counted(asks, says, low, end=1 << 30):
    """looks for a number in each request, in front of `end`, which goes with lengths of both frames, None if all are alike"""
    sizes = [(len(q), len(a)) for q, a in zip(asks, says)]
    if len(set(sizes)) == 1:
        return None
    n = min(end, *map(len, asks))
    every = (1 << len(asks)) - 1
    moves = [c not in (0, every) for c in columns(asks, n)]
    i = 0
    j = max(range(len(sizes)), key=lambda k: abs(sum(sizes[k]) - sum(sizes[0])))
    best = None
    rows = [number(q[:n], low) for q in asks]
    for bits in range(1, 17):
        mask = (1 << bits) - 1
        for at in range(n - bits + 1):
            shift = at if low else n - at - bits
            a, b = rows[i] >> shift & mask, rows[j] >> shift & mask
            if a == b:
                continue
            each, base = [], []
            for side in (0, 1):
                up, over = divmod(sizes[i][side] - sizes[j][side], a - b)
                if over or up < 0:
                    break
                each.append(up)
                base.append(sizes[i][side] - up * a)
            if len(each) < 2 or base[0] + each[0] < at + bits or base[1] + each[1] < 0:     # no frame has less than no words
                continue
            values = [r >> shift & mask for r in rows]
            if any((each[0] * c + base[0], each[1] * c + base[1]) != s for c, s in zip(values, sizes)):
                continue
            rank = sum(moves[at:at + bits]), -bits
            if best is None or rank > best[0]:
                best = rank, Count(at, bits, values, each, base)
    if not best:
        raise Unknown("no field tells how long a frame is")
    return best[1]


# ---- one direction ----
class Side:
    """all requests or all answers without parity bits, a head, then repeated words, then a check"""

    def __init__(self, rows, each, base, values):
        self.rows, self.each, self.base = rows, each, base
        self.values = values            # how many repeated words each frame has
        self.check = 0                  # bits of a check at its end
        self.may = None                 # places where a field may end, or None for any
        self.must = set()               # and where one has to
        self.lowest = None              # an end of a field next to a lowest bit of a count
        self.price = self.last = 0      # how odd its words are, if these have a parity bit, and how odd a last one is without a check

    @property
    def head(self):
        return self.base - self.check

    def words(self, e):
        """repeated words of a frame"""
        row, w = self.rows[e], self.each
        return [row[at:at + w] for at in range(self.head, self.head + w * self.values[e], w)]


# ---- parity ----
def even(cols):
    """what bits of a frame add up to in front of each column"""
    out = [0]
    for c in cols:
        out.append(out[-1] ^ c)
    return out


def rises(c, n):
    """does a bit of n frames in order of time change as rarely as a high one of a number which counts frames"""
    return 5 * ((c ^ c >> 1) & (1 << n - 1) - 1).bit_count() < n


def price(cols, still, sums, a, b, low, counts):
    """how odd a word from a to b would be, its last bit is a parity bit, `counts` holds columns of a count"""
    moving = [i for i in range(a, b) if not still[i]]
    if not moving:
        return 0.5 if any(cols[a:b]) else 3
    inside = sum(sums[p] ^ sums[a] in (0, sums[-1]) for p in range(moving[0] + 1, moving[-1] + 1))
    last = moving[-1] if still[b - 1] else moving[-2] if len(moving) > 1 else a - 1
    high = range(last + 1, b - 1) if low else range(a, moving[0])
    gone = b - 1 - a - sum(i < b - 1 for i in moving)
    cost = 1 + 6 * inside + 6 * still[b - 1]        # bits which add up to one number end a word
    if gone and len(high) == gone and not any(cols[i] for i in high):       # a small number, zeros above belong to it
        top = cols[last if low else moving[0]]
        if top in counts and b - a < 10:            # a long frame was too long to be heard, so a count may go higher
            return cost - gone / 16
        if top in counts or rises(top, sums[-1].bit_length()):
            return cost + gone / 16
    return cost + 8 * gone


def tiles(cols, every, odd, low, most=1, solid=None, counts=()):
    """cuts bits into words with a parity bit each, yields a price and ends of all words, up to `most` ways, best ones first

    `solid` is first and last place of a count, which shares its word with nothing that moves, `counts` holds its columns"""
    sums = [*even(cols), every]
    want = every if odd else 0
    still = [c in (0, every) for c in cols]
    best = {0: [(0, ())]}
    for b in range(2, len(cols) + 1):
        ways = []
        for a in range(b - 2, max(0, b - WIDE - 1) - 1, -1):
            if a in best and sums[a] ^ sums[b] == want and (not solid or alone(still, a, b, *solid)):
                cost = price(cols, still, sums, a, b, low, counts)
                ways += [(c + cost, (*ends, b)) for c, ends in best[a]]
        if ways:
            best[b] = sorted(ways, key=lambda w: w[0])[:most]
    yield from best.get(len(cols), [])


def alone(still, a, b, first, last):
    """does a word from a to b hold no part of a count, or all of it and nothing else that moves"""
    if b <= first or a >= last:
        return True
    return a <= first and last < b and all(still[i] for i in (*range(a, first), *range(last, b - 1)))


def parted(rows, each, base, values, odd, ends, front=""):
    """can these frames be words with a parity bit each, returns which of `ends` may be sizes of a check behind these

    `front` stands in front of all frames"""
    every = (1 << len(rows)) - 1
    sums = even([every * (b == "1") for b in front] + columns(rows, base))
    want, fits = every if odd else 0, {0}
    for b in range(2, len(sums)):
        if any(a in fits and sums[a] ^ sums[b] == want for a in range(max(0, b - WIDE - 1), b - 1)):
            fits.add(b)
    return [end for end in ends if len(front) + base - end in fits and steady(rows, each, base - end, values, odd)]


def steady(rows, each, head, values, odd):
    """do all repeated words behind a head have a right parity bit"""
    return not each or all(r[at:at + each].count("1") & 1 == odd for r, n in zip(rows, values) for at in range(head, head + n * each, each))


class Words:
    """places near a start of all frames from where these are words with a parity bit each, with a price of all words behind"""

    def __init__(self, rows, each, base, values, odd, ends, low, counts=()):
        self.every = every = (1 << len(rows)) - 1
        self.want, self.cols, self.low, self.counts = every if odd else 0, columns(rows, base), low, counts
        sums, still = [*even(self.cols), every], [c in (0, every) for c in self.cols]
        last = {base - end for end in ends if base >= end and steady(rows, each, base - end, values, odd)}
        self.cost = dict.fromkeys(last, 0)
        for a in range(max(last, default=0) - 2, -1, -1):
            some = [price(self.cols, still, sums, a, b, low, counts) + self.cost[b] for b in range(a + 2, min(a + WIDE + 1, base) + 1)
                    if b in self.cost and sums[a] ^ sums[b] == self.want]
            if some and a not in last:
                self.cost[a] = min(some)

    def first(self, front, alone=False):
        """price of all words with these bits in front, which may be a word `alone`, None if nothing suits"""
        n = len(front)
        if not n:
            return self.cost.get(0)
        cols = [self.every * (b == "1") for b in front] + self.cols[:WIDE + 1 - n]
        sums, still = [*even(cols), self.every], [c in (0, self.every) for c in cols]
        return min((price(cols, still, sums, 0, b, self.low, self.counts) + self.cost[b - n] for b in range(2, len(cols) + 1)
                    if b >= n + (not alone) and b - n in self.cost and sums[b] == self.want), default=None)


def tails(rows, odd):
    """sizes a last word may have, its parity bit counts too"""
    n = min(18, min(map(len, rows)))
    back = even([sum((r[-1 - i] == "1") << e for e, r in enumerate(rows)) for i in range(n)])
    want = (1 << len(rows)) - 1 if odd else 0
    return [i for i in range(2, n + 1) if back[i] == want and i < 18]


def unparity(rows, each, base, values, odd, tail, low, most=1, solid=None, counts=()):
    """takes a parity bit away behind each word, `tail` bits hold a check, yields up to `most` ways to do so"""
    head = base - tail
    if head < 0 or not steady(rows, each, head, values, odd):
        return
    every, end = (1 << len(rows)) - 1, columns([row[len(row) - tail:] for row in rows], tail)
    last = price(end, [c in (0, every) for c in end], [*even(end), every], 0, tail, low, counts) if tail else 0
    for cost, ends in tiles(columns(rows, head), every, odd, low, most, solid, counts):
        out = []
        for row, n in zip(rows, values):
            cuts = [*ends, *[head + each * (i + 1) for i in range(n)], *([len(row)] if tail else [])]
            out.append("".join(row[a:b - 1] for a, b in zip([0] + cuts, cuts)))
        side = Side(out, max(each - 1, 0), base - len(ends) - (tail > 0), values)
        side.must = {b - i - 1 for i, b in enumerate(ends)} | ({side.base} if tail else set())
        side.may = {0} | side.must
        side.price, side.last = cost, last
        yield side


# ---- what an answer holds ----
class Link:
    """bits of an answer which come from bits of a request"""

    def __init__(self, to, at, bits, kind, add):
        self.to, self.at, self.bits = to, at, bits      # first place in an answer and in a request
        self.kind, self.add = kind, add                 # xor or sum, and with what
        self.two, self.spare = False, 0                 # may this be two numbers, and how many bits at its high end are copies


def links(ask, say, low):
    """copies in a head of an answer, returns these and places nobody explains"""
    n = len(ask.rows)
    every = (1 << n) - 1
    qs, cs = columns(ask.rows, ask.head), columns(say.rows, say.head)
    where = {}
    for j, c in enumerate(qs):
        if c not in (0, every):
            where.setdefault(c, []).append(j)
            where.setdefault(c ^ every, []).append(j)
    quiet = [c in (0, every) for c in cs]
    froms = [[] if q else where.get(c, []) for c, q in zip(cs, quiet)]
    out, i = [], 0
    while i < len(cs):
        most, src = 0, None
        for j in froms[i]:
            k = 1
            while i + k < len(cs) and j + k in froms[i + k]:
                k += 1
            if k > most:
                most, src = k, j
        if most:
            out.append(Link(i, src, most, "xor", "".join(str(int(cs[i + k] != qs[src + k])) for k in range(most))))
        i += max(most, 1)
    dark = [i for i in range(len(cs)) if not quiet[i] and not froms[i]]
    alive = moving(ask)
    for x, y in zip(out[:-1], out[1:]):         # a copied bit in between never changed by chance
        a, b, by = x.to + x.bits, y.to, x.at - x.to
        if y.at - y.to == by and a < b and all(quiet[a:b]) and all(alive[a + by:b + by]):
            y.add = x.add + "".join(str(int(cs[i] != qs[i + by])) for i in range(a, b)) + y.add
            y.at, y.to, y.bits, x.bits = x.at, x.to, y.to + y.bits - x.to, 0
    out = [x for x in out if x.bits]
    if sum(k.bits * (n - 1) - log2(2 * len(qs)) for k in out) < -12:    # few frames, so many bits go with others by chance
        raise Unknown(ORPHAN)
    if ask.may is not None and say.may is not None:
        for k in out:                   # a parity bit tells where fields end, so constant bits next to a copy belong to it
            x = k.to - max(p for p in say.may if p <= k.to)
            y = min((p for p in say.may if p >= k.to + k.bits), default=k.to + k.bits) - k.to - k.bits
            if not x + y or k.at - x not in ask.may or k.at + k.bits + y not in ask.may or k.at + k.bits + y > len(qs) or k.to + k.bits + y > len(cs):
                continue
            sides = [(i, k.at + i - k.to) for i in (*range(k.to - x, k.to), *range(k.to + k.bits, k.to + k.bits + y))]
            if all(quiet[i] and qs[j] in (0, every) for i, j in sides):
                k.to, k.at, k.bits = k.to - x, k.at - x, k.bits + x + y
                k.add = "".join(str(int(cs[k.to + i] != qs[k.at + i])) if (i < x or i >= k.bits - y) else k.add[i - x] for i in range(k.bits))
    return out, dark, quiet


def runs(places):
    out = []
    for i in places:
        if out and out[-1][1] == i:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return out


def differ(ask, say, at, to, bits, low):
    """what an answer adds to a number of its request, or None if that is not always one number"""
    mask, add = (1 << bits) - 1, None
    for q, a in zip(ask.rows, say.rows):
        d = number(a[to:to + bits], low) - number(q[at:at + bits], low) & mask
        if add is None:
            add = d
        elif d != add:
            return None
    return add


def added(ask, say, low, out, dark, solid, apart=False, step=1):
    """finds numbers of an answer which are a number of a request and something more

    a bit in a number which always turns may start one more, surely if both parts add the same, or if they shall be `apart`,
    `step` holds bits of a character, as a number ends where one ends"""
    left, dark = [], list(dark)
    owner = {i: k.at + i - k.to for k in out for i in range(k.to, k.to + k.bits)}
    turns = {i for k in out if k.kind == "xor" for i in range(k.to, k.to + k.bits) if k.add[i - k.to] == "1"}

    def again(i, j, n, add):
        """does a next number, which starts behind n bits, add as much as these do"""
        for m in range(n, 0, -1):       # it may be shorter
            x, at = (i + n, j + n) if low else (i + 1 - n - m, j + 1 - n - m)
            d = differ(ask, say, at, x, m, low) if min(x, at) >= 0 and x + m <= say.head and at + m <= ask.head else None
            if d is not None:
                return d == add & (1 << m) - 1 and add >> m in (0, (1 << n - m) - 1)
        return False

    still = {i for i, c in enumerate(columns(ask.rows, ask.head)) if c in (0, (1 << len(ask.rows)) - 1)}
    while dark:
        a, b = runs(dark)[0 if low else -1]
        got = None
        for t in range(1, PIECE):       # a lowest bit is a copy or its opposite
            i = a - t if low else b + t - 1
            if i not in owner or got:
                break
            j, most, add = owner[i], 0, 0
            for n in range(1, PIECE + 1):
                x, at = (i, j) if low else (i + 1 - n, j + 1 - n)
                if x < 0 or at < 0 or x + n > say.head or at + n > ask.head or not solid.isdisjoint(range(at, at + n)):
                    break
                if any(x < p < x + n for p in say.must) or any(at < p < at + n for p in ask.must):
                    break
                d = differ(ask, say, at, x, n, low)
                if d is None:
                    break
                most, add = n, d
            two = [n for n in range(t + 1, most) if (i + n if low else i - n) in turns]
            most = next((n for n in two if apart or again(i, j, n, add & (1 << n) - 1)), most)
            most -= (i + most if low else most - i - 1) % step
            # a rare carry into higher bits may not have been heard, so these belong to this number as well
            top = max([n for n in range(1, most + 1) if (i + n - 1 if low else i + 1 - n) in dark], default=0)
            if top > t:
                heard = top
                while top < most and (j + top if low else j - top) not in still:
                    top += 1
                most = top
                x, at = (i, j) if low else (i + 1 - most, j + 1 - most)
                got = Link(x, at, most, "sum", add & (1 << most) - 1)
                got.two, got.spare = any(n < most for n in two), most - heard
        if not got:
            left += range(a, b)
            dark = [i for i in dark if not a <= i < b]
            continue
        keep = []
        for k in out:                   # what of a copy is not part of this number
            if k.kind == "sum":
                keep.append(k)
                continue
            for x, y in ((k.to, min(k.to + k.bits, got.to)), (max(k.to, got.to + got.bits), k.to + k.bits)):
                if x < y:
                    keep.append(Link(x, k.at + x - k.to, y - x, "xor", k.add[x - k.to:y - k.to]))
        out[:] = keep + [got]
        inside = range(got.to, got.to + got.bits)
        owner = {i: j for i, j in owner.items() if i not in inside}
        dark = [i for i in dark if i not in inside]
    return left


class Reads:
    """words of an answer which come from memory"""

    def __init__(self, to, bits, times, at, size, hits):
        self.to, self.bits, self.times = to, bits, times        # first bit in a head, bits of a word, words in a head
        self.at, self.size, self.hits = at, size, hits          # which bits of a request tell a place


def walk(places, words, w):
    """how many bits of these words were heard twice, or -1 if a place holds two different words"""
    memory, hits = {}, 0
    parts = [(0, min(w, 16))] + ([(16, w - 16)] if w > 16 else [])
    for p, row in zip(places, words):
        for x in row:
            for shift, n in parts:
                v = x >> shift & (1 << n) - 1
                have, m = memory.get(p & 63, (0, 0))
                both = m & (1 << n) - 1
                if (have ^ v) & both:
                    return -1
                hits += bin(both).count("1")
                memory[p & 63] = have | v, m | (1 << n) - 1
                p += 1
    return hits


def suits(side, x, y, w):
    """may words of w bits stand from x to y"""
    ends = {*range(x, y + 1, w)}
    return side.may is None or ends <= side.may and all(p in ends for p in side.must if x < p < y)


def agreeing(ask, say, low, dark):
    """yields bits of a request which may tell a place, as rows with one place agree in all dark bits of an answer"""
    moves = [c not in (0, (1 << len(ask.rows)) - 1) for c in columns(ask.rows, ask.head)]
    held = ["".join(row[i] for i in dark) for row in say.rows]
    asks = [number(q[:ask.head], low) for q in ask.rows]
    for size in range(PLACES, 0, -1):
        mask = (1 << size) - 1
        for at in range(ask.head - size + 1):
            n = sum(moves[at:at + size])        # with few frames one bit of a place may never change
            if (n == size or n == PLACES - 1 and len(ask.rows) < 24) and (ask.may is None or (at if low else at + size) in ask.may):
                shift = at if low else ask.head - at - size
                places = [q >> shift & mask for q in asks]
                first = {}
                if all(first.setdefault(p, h) == h for p, h in zip(places, held)):
                    yield size, at, places


def hopeless(ask, say, low):
    """do bits in front of any check and of a last number follow from no part of a request, whatever a check may be"""
    if say.each or say.base < 64:
        return False
    say.check, end = 16, say.base - 48
    try:
        look, dark, _ = links(ask, say, low)
        dark = [i for i in added(ask, say, low, look, dark, set()) if i < end]
    finally:
        say.check = 0
    return bool(dark) and next(agreeing(ask, say, low, dark), None) is None


KNOWN = {}              # what `recalled` found before, as many sums get a try with the same bits


def token(rows):
    """a number for these frames, one for each content"""
    return KNOWN.setdefault(tuple(rows), len(KNOWN))


def recalled(ask, say, low, dark, more, step):
    """a place in a request with which words of an answer go, `more` if repeated words come from memory too"""
    limits = [None if side.may is None else frozenset(side.may) for side in (ask, say)]
    both = token(ask.rows), token(say.rows)
    key = both, ask.head, say.head, low, tuple(dark), more, step, frozenset(say.must), *limits
    if key not in KNOWN:
        try:
            KNOWN[key] = memory(ask, say, low, dark, more, step, both)
        except Unknown as e:
            KNOWN[key] = e
    got = KNOWN[key]
    if isinstance(got, Unknown):
        raise got
    return got


def memory(ask, say, low, dark, more, step, both):
    """looks for a place and words, as `recalled` does, `both` are numbers of these frames"""
    key = both, ask.head, low, tuple(dark), ask.may and frozenset(ask.may)
    if key not in KNOWN:
        KNOWN[key] = list(agreeing(ask, say, low, dark))
    ways, shapes = KNOWN[key], []       # first bit, bits of a word, words in a head
    if more:
        w = say.each
        a = min(dark, default=say.head)
        n = (say.head - a + w - 1) // w
        if say.head - n * w >= 0:
            shapes.append((say.head - n * w, w, n))
    else:
        a, b = min(dark), max(dark) + 1
        for over in range(5):           # a bit of a word may be constant or a copy by chance
            for x in range(a, a - over - 1, -1):
                y = b + over - a + x
                if x >= 0 and y <= say.head and (y - x) % step == 0:
                    shapes += [(x, w, (y - x) // w) for w in range(step, WIDE + 1, step) if (y - x) % w == 0 and suits(say, x, y, w)]
    best = None

    def words(to, w, n):
        for e, row in enumerate(say.rows):
            got = [row[i:i + w] for i in range(to, to + n * w, w)] + (say.words(e) if more else [])
            yield [number(x, low) for x in got]
    for to, w, n in shapes[:max(16, 4000 // len(ways))] if ways else ():    # with few exchanges any bits may tell a place
        over = max(say.head - to if more else n * w - len(dark), 0)
        for size, at, places in ways:
            key = both, low, size, at, to, w, n, more and (say.head, say.each)
            if key not in KNOWN:
                KNOWN[key] = walk(places, words(to, w, n), w)       # most places show soon who is wrong
            hits = KNOWN[key]
            if hits > 8 and (best is None or (-over, hits) > best[0]):
                best = (-over, hits), Reads(to, w, n, at, size, hits)
    if not best:
        raise Unknown(ORPHAN)
    return best[1]
