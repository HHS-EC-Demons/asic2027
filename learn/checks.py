#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds a crc, a sum or an xor at an end of frames without knowing any of its numbers

a row is a frame as a text of 0 and 1 in order of time, its last bits are its check
"""

from copy import copy
from functools import lru_cache
from itertools import islice


def turn(bits):
    return bits[::-1]


# ---- crc ----
def rest(a, g):
    """what is left of a polynomial"""
    n = g.bit_length()
    while a.bit_length() >= n:
        a ^= g << a.bit_length() - n
    return a


def divisor(a, b):
    while b:
        a, b = b, rest(a, b)
    return a


def generator(*sides):
    """two frames of one length differ by a multiple of a crc polynomial, whatever its first value is"""
    g = 0
    for rows in sides:
        first = {}
        for r in rows:
            v = int(r or "0", 2)
            d = v ^ first.setdefault(len(r), v)
            if d:
                g = divisor(g, d // (d & -d))       # a crc polynomial has a 1 at its low end, so zeros there tell nothing
                if g < 8:
                    return 0
    return g


def times(a, b, g):
    out = 0
    while b:
        if b & 1:
            out ^= a
        a, b = rest(a << 1, g), b >> 1
    return out


@lru_cache(1 << 14)
def power(n, g):
    """x to n, also for n below 0"""
    k = g.bit_length() - 1
    step = 2 if n >= 0 else (g ^ 1 | 1 << k) >> 1 if g & 1 else 0
    if n < 0:
        step = (g >> 1) if g & 1 else 0         # x times this is g + 1, so 1
    out, n = rest(1, g), abs(n)
    step = rest(step, g)
    while n:
        if n & 1:
            out = times(out, step, g)
        step, n = times(step, step, g), n >> 1
    return out


class Crc:
    """poly with its highest power, first value and a last xor, all with highest power on top"""

    def __init__(self, g, turned):
        self.g, self.bits, self.turned = g, g.bit_length() - 1, turned
        self.init = self.xor = 0
        self.swapped = False            # takes each field from its other end

    def heard(self, row):
        c = row[-self.bits:]
        return int(turn(c) if self.turned else c, 2)

    def left(self, row):
        """what first value and last xor add to this frame"""
        return rest(int(row[:-self.bits] or "0", 2) << self.bits, self.g) ^ self.heard(row)

    def fits(self, row):
        return self.left(row) == times(self.init, power(len(row) - self.bits, self.g), self.g) ^ self.xor

    def alike(self, n):
        """copies with a simple first value or a simple last xor, which say no other for n bits of data"""
        full, out = (1 << self.bits) - 1, []
        left = times(self.init, power(n, self.g), self.g) ^ self.xor
        for simple in (0, full):
            for init, xor in ((simple, left ^ times(simple, power(n, self.g), self.g)), (times(left ^ simple, power(-n, self.g), self.g), simple)):
                one = copy(self)
                one.init, one.xor = init, xor
                out.append(one)
        return out


def lefts(crc, rows):
    """what is left for each length, or None if frames of one length differ"""
    out = {}
    for r in rows:
        v = crc.left(r)
        if out.setdefault(len(r) - crc.bits, v) != v:
            return None
    return out


def one(values):
    """a set with one value which all of these have, or an empty one"""
    first = {next(values)}
    return first if all(v in first for v in values) else ()


def starts(crc, left):
    """a first value and a last xor which explain what is left at each length, simple ones first

    returns 2 if one of these is simple, 1 if both are any numbers, or 0"""
    g, full = crc.g, (1 << crc.bits) - 1
    ups = {n: power(n, g) for n in left}
    tries = []
    for xor in (0, full):
        inits = one(times(v ^ xor, power(-n, g), g) for n, v in left.items())
        if inits:
            init = inits.pop()
            tries.append((init not in (0, full), bool(xor), init, xor))
    for init in (0, full):
        xors = one(v ^ times(init, ups[n], g) for n, v in left.items())
        if xors:
            tries.append((True, bool(init), init, xors.pop()))
    simple = bool(tries)
    if not tries:
        for init in solve(crc, left, ups):
            xors = one(v ^ times(init, ups[n], g) for n, v in left.items())
            if xors:
                tries.append((True, True, init, xors.pop()))
    if not tries:
        return 0
    _, _, crc.init, crc.xor = min(tries)
    return 1 + simple


@lru_cache(1 << 12)
def moved(v, g):
    """for each bit of v times something, which bits of this something move it"""
    k, by = g.bit_length() - 1, []
    for _ in range(k):
        by.append(v)
        v = rest(v << 1, g)
    return [sum((x >> bit & 1) << i for i, x in enumerate(by)) for bit in range(k)]


def solve(crc, left, ups):
    """first values for which all lengths ask for one last xor, linear over single bits"""
    k = crc.bits
    lengths = sorted(left)
    base = lengths[0]
    lines = []                              # each a mask of bits of a first value, and what these add up to
    for n in lengths[1:]:
        want = left[n] ^ left[base]
        lines += [(mask, want >> bit & 1) for bit, mask in enumerate(moved(ups[n] ^ ups[base], crc.g))]
    solved = {}
    for mask, v in lines:
        for top, (m, w) in solved.items():
            if mask >> top & 1:
                mask, v = mask ^ m, v ^ w
        if not mask:
            if v:
                return []
            continue
        top = mask.bit_length() - 1
        for t, (m, w) in list(solved.items()):
            if m >> top & 1:
                solved[t] = m ^ mask, w ^ v
        solved[top] = mask, v
    free = [i for i in range(k) if i not in solved]
    out = []
    for pick in range(1 << min(len(free), 4)):
        init = sum((pick >> i & 1) << f for i, f in enumerate(free[:4]))
        for top, (m, w) in solved.items():
            if (bin(m & init & ~(1 << top)).count("1") + w) & 1:
                init |= 1 << top
        out.append(init)
    return out


def factors(g, most=16):
    """polynomials without a divisor of their own whose product is g, only these with a degree up to `most`"""
    out, x = [], 2
    for d in range(1, most + 1):
        x = times(x, x, g) if g > 3 else 0      # x to 2^d, so x + this holds all factors of degree d
        both = divisor(g, x ^ 2)
        for f in split(both, d) if both > 1 else ():
            while g > 1 and not rest(g, f):
                g = quotient(g, f)
                out.append(f)
        x = rest(x, g) if g > 1 else 0
    return out


def split(g, d):
    """g is a product of different factors of degree d"""
    if g.bit_length() - 1 <= d:
        return [g]
    for a in range(2, 1 << 12):
        t = s = rest(a, g)
        for _ in range(d - 1):
            s = times(s, s, g)
            t ^= s
        f = divisor(g, t)
        if 1 < f < g:
            return split(f, d) + split(quotient(g, f), d)
    return []


def quotient(a, g):
    out, n = 0, g.bit_length()
    while a.bit_length() >= n:
        k = a.bit_length() - n
        out, a = out | 1 << k, a ^ g << k
    return out


def part(g, sizes):
    """a divisor of g with one of these degrees, or None"""
    ways = {0: 1}                       # a product for each degree
    for f in factors(g):
        for k, p in sorted(ways.items(), reverse=True):
            ways.setdefault(k + f.bit_length() - 1, product(p, f))
    return next((ways[k] for k in sizes if k in ways), None)


def product(a, b):
    """a product of two polynomials"""
    out = 0
    while b:
        out, a, b = out ^ a * (b & 1), a << 1, b >> 1
    return out


def follows(rows):
    """how many last bits have to be a check since these follow from others, fewest and most"""
    n, every, basis, last, first = len(rows[0]), (1 << len(rows)) - 1, [], -1, None
    for j in range(n):
        c = int("".join(r[j] for r in rows), 2)
        if c in (0, every):
            continue
        for x in [every, *basis]:
            c = min(c, c ^ x)
        if c:
            basis.append(c)
            last = j
        elif first is None:
            first = j
    return (n - first, n - 1 - last) if first is not None and last < first else (1, 0)


def crc_of(rows, sizes=range(16, 2, -1)):
    """a crc whose bits stand in order of a line, its highest power first or last"""
    g = generator(rows)
    if g.bit_length() - 1 in sizes and g & 1:
        return Crc(g, False)
    for k in sizes:
        if min(map(len, rows)) > k:
            g = generator([r[:-k] + turn(r[-k:]) for r in rows])
            if g.bit_length() - 1 == k:
                return Crc(g, True)
    return None


def crc_of_few(some, sizes=range(16, 2, -1)):
    """a crc of frames of one length with few values, so all which differs has more in common than a polynomial

    if values so far tell all others, each divisor does for these what a true polynomial does"""
    if any(len({len(r) for r in rows}) > 1 for rows in some):
        return None
    ends = [follows(sorted(set(rows))) for rows in some]
    few, most = max(f for f, _ in ends), min(m for _, m in ends)
    fit = [k for k in sorted(sizes, key=lambda k: (k not in (16, 8), -k)) if few <= k <= most]
    g = generator(*some) if fit else 0
    k = g.bit_length() - 1
    if k > 2 and (k in fit or k > max(sizes)):
        g = g if k in fit else part(g, fit)
        if g:
            return Crc(g, False)
    for k in fit:
        g = generator(*[[r[:-k] + turn(r[-k:]) for r in rows] for rows in some])
        g = g if g.bit_length() - 1 == k else part(g, [k]) if g.bit_length() - 1 > max(sizes) else None
        if g:
            return Crc(g, True)
    return None


# ---- sums ----
WIDE = 32               # most bits of a field
HEAD = 80               # most bits in front of repeated words


class Sums:
    """a sum or an xor of pieces of k bits, each field cut from its low end"""

    def __init__(self, kind, bits, minus, cuts, start, word, init=0):
        self.kind, self.bits, self.minus, self.init = kind, bits, minus, init
        self.cuts = cuts                # where fields of a head end, last one is where repeated words start
        self.start, self.word = start, word

    def weights(self, low, long):
        """place of each column of a head in its piece"""
        out, a = [], 0
        for b in self.cuts:
            out += [(j if low else b - a - 1 - j) % self.bits for j in range(b - a)]
            a = b
        while a < long:
            out += [(j if low else self.word - 1 - j) % self.bits for j in range(self.word)]
            a += self.word
        return out[:long]


def pieces(v, k, kind):
    """what a field with value v adds"""
    out = 0
    while v:
        out = out ^ v & (1 << k) - 1 if kind == "xor" else out + (v & (1 << k) - 1)
        v >>= k
    return out & (1 << k) - 1


def fitting(rows, k, cuts, start, word, low, kinds):
    """tells for each frame what all fields add, returns kinds of checks which suit with their first values"""
    out = []
    for kind in kinds:
        ways = [set(), set()][:1 + (kind == "sum")]
        for r in rows:
            r = turn(r) if low else r           # numbers with their high bit first
            n = len(r)
            x = 0
            ends = [0, *cuts, *range(start + word, n - k + 1, word)] if word else [0, *cuts]
            for a, b in zip(ends, ends[1:]):
                v = pieces(int(r[n - b:n - a] if low else r[a:b], 2), k, kind)
                x = x ^ v if kind == "xor" else x + v
            c = int(r[:k] if low else r[-k:], 2)
            for way, sign in zip(ways, (1, -1)):
                way.add((c ^ x if kind == "xor" else sign * c - x) & (1 << k) - 1)
            if all(len(way) > 1 for way in ways):
                break
        for minus, way in enumerate(ways):
            if len(way) == 1:
                out.append((kind, bool(minus), way.pop()))
                break
    return out


@lru_cache(256)
def upright(rows, n):
    """first n columns of frames, a first value may turn all bits of one"""
    every, out = (1 << len(rows)) - 1, []
    for bits in islice(zip(*rows), max(n, 0)):
        v = int("".join(bits), 2)
        out.append(v ^ every if v & 1 else v)
    return out


def sums_of(side, low, step=1, stops=(), known=(), sizes=range(16, 2, -1), kinds=("xor", "sum")):
    """a sum or an xor behind fields nobody has cut yet, `stops` are places where a field ends, `known` are whole fields

    lowest bit of a check is an xor of lowest bits of all pieces, which tells where these are"""
    rows = side.rows
    every = (1 << len(rows)) - 1

    def column(bits):
        v = int("".join(bits), 2)
        return v ^ every if v & 1 else v        # a first value may turn all of them

    cols = find = None
    if side.may is None:
        cols = upright(tuple(rows), side.base)
        inside = {i for a, b in known for i in range(a, b)}
        find = Few([0 if i in inside else c for i, c in enumerate(cols[:HEAD])], len(rows) - 3, low, step)
    for k in sizes:
        long = side.base - k
        if long < (not side.each) or k % step or side.may is not None and long not in side.may:
            continue
        if len({r[-k:] for r in rows}) == 1:
            continue
        if side.may is not None:
            shapes = [(tuple(sorted(p for p in side.may if 0 < p <= long)), long, side.each)]
        else:
            shapes = lowest(side, long, k, low, stops, known, cols, find, column, step)
        for cuts, start, word in shapes:
            got = fitting(rows, k, cuts, start, word, low, kinds)
            for kind, minus, init in got:
                yield Sums(kind, k, minus, cuts, start, word, init)
            if got:
                break


def lowest(side, long, k, low, stops, known, cols, find, column, step):
    """ways to cut frames whose lowest bits add up to a lowest bit of a check, few fields first"""
    rows = side.rows
    goal = column(r[-k if low else -1] for r in rows)
    tails = []                                  # start and bits of repeated words, and what their lowest bits add up to
    if side.each:
        w = side.each
        for start in (long, long - w):
            if start >= 0:
                bits = []
                for r in rows:
                    at = [p + j if low else p + w - 1 - j for p in range(start, len(r) - k, w) for j in range(0, w, k)]
                    bits.append(str(sum(r[i] == "1" for i in at) & 1))
                tails.append((start, w, column(bits)))
    else:
        tails.append((long, 0, 0))
        for w in range(max(3, step), min(WIDE, long // 2) + 1):
            x, p = 0, long
            while w % step == 0 and p >= w:
                p -= w
                for j in range(0, w, k):
                    x ^= cols[p + j if low else p + w - 1 - j]
                if p + w < long:
                    tails.append((p, w, x))
    out = []
    for start, w, x in tails:
        if start > HEAD:
            continue
        sure = {p for p in stops if 0 < p < start} | ({0} if low else {start}) if start else set()
        sure = {p if low else p - 1 for p in sure}      # a field starts or ends here, so its lowest bit is known
        for a, b in known:
            if b <= start:
                stops = {*stops, a, b}
                sure |= set(range(a, b, k) if low else range(b - 1, a - 1, -k))
        for i in sure:
            x ^= cols[i]
        places = find.upto(start, goal ^ x, not w or side.each > 0)
        if places is None:
            continue
        for picked in find.others(places, start):
            if not sure & set(picked):
                ends = {p if low else p + 1 for p in sure | set(picked)} | {p for p in stops if p < start} | {start}
                out.append((len(picked) + (w > 0), len(out), (tuple(shorter(sorted(ends - {0}), k, low)), start, w)))
    return [shape for _, _, shape in sorted(out)[:6]]


def shorter(ends, k, low):
    """no field is longer than our language allows"""
    out, a, most = [], 0, WIDE // k * k
    for b in ends:
        while b - a > WIDE:
            a += most if low else (b - a) % most or most
            out.append(a)
        out.append(b)
        a = b
    return out


class Few:
    """finds columns in front of a place which add up to a goal"""

    def __init__(self, cols, most, low, step):
        self.cols, self.most = cols, most
        self.at = [i for i, c in enumerate(cols[:HEAD]) if c and (i % step == 0 if low else i % step == step - 1)]
        self.ones, self.twos = {}, {}           # a sum, and columns of it, one with an early last column if there are more
        self.lines, self.sizes = [], []         # highest bit, a sum of columns and which these are, and how many lines each prefix has
        for n, i in enumerate(self.at):
            self.sizes.append(len(self.lines))
            v, who = cols[i], 1 << n
            for top, x, y in self.lines:
                if v >> top & 1:
                    v, who = v ^ x, who ^ y
            if v:
                self.lines.append((v.bit_length() - 1, v, who))
            for j in self.at[:n]:
                self.twos.setdefault(cols[i] ^ cols[j], (j, i))
            self.ones.setdefault(cols[i], i)
        self.sizes.append(len(self.lines))

    def others(self, places, start):
        """columns which are alike tell nothing apart, returns up to 8 ways to pick these"""
        out = [()]
        for p in places:
            alike = [p] + [i for i in self.at if i < start and i != p and self.cols[i] == self.cols[p]]
            out = [(*o, i) for o in out for i in alike][:8]
        return out

    def upto(self, start, goal, deep):
        if goal == 0:
            return ()
        ones, twos, cols = self.ones, self.twos, self.cols
        if ones.get(goal, start) < start:
            return (ones[goal],)
        late = 0, start                         # a pair which comes too late
        if twos.get(goal, late)[1] < start:
            return twos[goal]
        n = 0
        for i in self.at:
            if i >= start:
                break
            n += 1
            got = twos.get(goal ^ cols[i], late)
            if got[1] < start and i not in got:
                return (*got, i)
        if n <= self.most:                      # more frames than columns, so only one sum can fit
            who = 0
            for top, x, y in self.lines[:self.sizes[n]]:
                if goal >> top & 1:
                    goal, who = goal ^ x, who ^ y
            return None if goal else tuple(self.at[i] for i in range(n) if who >> i & 1)
        if deep:
            for v, two in twos.items():
                got = twos.get(goal ^ v, late)
                if got[1] < start > two[1] and not set(got) & set(two):
                    return got + two
        return None
