#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds a crc, a sum or an xor at the end of frames without knowing any of its numbers

a row is a frame as a text of 0 and 1 in order of time, its last bits are its check
"""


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


def generator(rows):
    """two frames of one length differ by a multiple of a crc polynomial, whatever its first value is"""
    first, g = {}, 0
    for r in rows:
        v = int(r, 2)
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


def lefts(crc, rows):
    """what is left for each length, or None if frames of one length differ"""
    out = {}
    for r in rows:
        v = crc.left(r)
        if out.setdefault(len(r) - crc.bits, v) != v:
            return None
    return out


def starts(crc, left):
    """a first value and a last xor which explain what is left at each length, simple ones first"""
    g, full = crc.g, (1 << crc.bits) - 1
    ups = {n: power(n, g) for n in left}
    tries = []
    for xor in (0, full):
        inits = {times(v ^ xor, power(-n, g), g) for n, v in left.items()}
        if len(inits) == 1:
            init = inits.pop()
            tries.append((init not in (0, full), bool(xor), init, xor))
    for init in (0, full):
        xors = {v ^ times(init, ups[n], g) for n, v in left.items()}
        if len(xors) == 1:
            tries.append((True, bool(init), init, xors.pop()))
    if not tries:
        for init in solve(crc, left, ups):
            xors = {v ^ times(init, ups[n], g) for n, v in left.items()}
            if len(xors) == 1:
                tries.append((True, True, init, xors.pop()))
    if not tries:
        return False
    _, _, crc.init, crc.xor = min(tries)
    return True


def solve(crc, left, ups):
    """first values for which all lengths ask for one last xor, linear over single bits"""
    k = crc.bits
    lengths = sorted(left)
    base = lengths[0]
    lines = []                              # each a mask of bits of a first value, and what these add up to
    for n in lengths[1:]:
        want = left[n] ^ left[base]
        by = [times(1 << i, ups[n] ^ ups[base], crc.g) for i in range(k)]
        for bit in range(k):
            lines.append((sum((v >> bit & 1) << i for i, v in enumerate(by)), want >> bit & 1))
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


# ---- sums ----
WIDE = 32               # most bits of a field
HEAD = 80               # most bits in front of repeated words


class Sums:
    """a sum or an xor of pieces of k bits, each field cut from its low end"""

    def __init__(self, kind, bits, minus, cuts, start, word):
        self.kind, self.bits, self.minus = kind, bits, minus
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
    """tells for each frame what all fields add, returns kinds of checks which suit"""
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
                out.append((kind, bool(minus)))
                break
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
        cols = [column(r[i] for r in rows) for i in range(min(side.base, 8 * HEAD))]
        inside = {i for a, b in known for i in range(a, b)}
        find = Few([0 if i in inside else c for i, c in enumerate(cols)], len(rows) - 9, low, step)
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
            for kind, minus in got:
                yield Sums(kind, k, minus, cuts, start, word)
            if got:
                break
