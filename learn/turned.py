#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds a crc which takes each field from its other end, so places where fields end are part of this puzzle

a bit in place i of a field from a to b counts like one in place a + b - 1 - i of a common crc
"""

from itertools import combinations, islice

from checks import Crc, crc_of, divisor, lefts, power, rest, starts, times, turn
from rule import WIDE, columns

PROOF = 14              # so many bits have to fit beyond what cuts leave open, or all may do so by chance
CUT = 5                 # bits which one more cut leaves open
KNOWN = {3: (0x3,), 4: (0x3, 0xF), 5: (0x05, 0x09, 0x15), 6: (0x03, 0x07, 0x19, 0x27, 0x2F), 7: (0x09, 0x45, 0x4F, 0x65),
         8: (0x07, 0x1D, 0x2F, 0x31, 0x39, 0x49, 0x9B, 0xA7, 0xCF, 0xD5), 10: (0x175, 0x233, 0x3D9), 11: (0x307, 0x385),
         12: (0x80F, 0xD31, 0xF13), 13: (0x1CF5,), 14: (0x805, 0x202D, 0x372B), 15: (0x4599, 0x6815),
         16: (0x0589, 0x080B, 0x1021, 0x1DCF, 0x3D65, 0x5935, 0x6F63, 0x755B, 0x8005, 0x8BB7, 0xA097, 0xC867)}


def swap(row, cuts, word, k):
    """a frame with each field turned around, so a common crc fits"""
    out, a = "", 0
    for b in cuts:
        out += turn(row[a:b])
        a = b
    end = len(row) - k
    while word and a < end:
        out += turn(row[a:a + word])
        a += word
    return out + row[end:]


def solve(cols, targets):
    """each target as an xor of columns, returns a mask of these for each, or None"""
    basis = []
    for i, c in enumerate(cols):
        by = 1 << i
        for low, v, made in basis:
            if c & low:
                c, by = c ^ v, by ^ made
        if c:
            basis.append((c & -c, c, by))
    out = []
    for t in targets:
        by = 0
        for low, v, made in basis:
            if t & low:
                t, by = t ^ v, by ^ made
        if t:
            return None
        out.append(by)
    return out


def shapes(side, k, step):
    """where repeated words start and how long one is, none first"""
    long = side.base - k
    if side.each:
        return [(long, side.each)] + [(long - side.each, side.each)] * (long >= side.each)
    return [(long, 0)] + [(long - n * w, w) for w in range(step, WIDE + 1, step) for n in range(2, long // w + 1)]


class Flat:
    """frames of one length as columns, so many crcs are quick to try"""

    def __init__(self, side, step):
        self.side, self.step, self.cols = side, step, columns(side.rows, side.base)
        self.every = (1 << len(side.rows)) - 1
        self.basis = [(-1, 1, self.every, 0)]           # place of a column, its lowest bit, a sum and which columns this is
        self.twins = {}                                 # columns which move with one in front of these only, as bits of a count from 1 to 2 do
        self.clear = 0                                  # up to this place all columns differ enough to tell what each does
        for i, c in enumerate(self.cols):
            by = 1 << i
            if self.clear == i and len(self.basis) < len(side.rows) - 3:
                self.clear += 1
            if c not in (0, self.every):
                for _, low, v, made in self.basis:
                    if c & low:
                        c, by = c ^ v, by ^ made
                if c:
                    self.basis.append((i, c & -c, c, by))
                    continue
                one = (by ^ 1 << i).bit_length() - 1
                if by.bit_count() == 2 and one not in self.twins:
                    self.twins[one] = i
                else:
                    self.clear = min(self.clear, i)

    def made(self, t, start):
        """columns in front of a place which add up to t, or None"""
        by = 0
        for i, low, v, made in self.basis:
            if i >= start:
                break
            if t & low:
                t, by = t ^ v, by ^ made
        return None if t else by

    def cuts(self, crc):
        """ends of fields in front of repeated words, and bits of such a word, or None"""
        k, cols, base = crc.bits, self.cols, self.side.base
        long = base - k
        heard = [cols[base - k + b] if crc.turned else cols[base - 1 - b] for b in range(k)]
        ups = powers(crc.g, long)

        def target(b, start, word, t):
            for a in range(start, long, word or long + 1) if word else ():
                for i in range(a, a + word):
                    if ups[long - 1 - (2 * a + word - 1 - i)] >> b & 1:
                        t ^= cols[i]
            return t

        ways = [(long, 0)] * (long <= self.clear)
        for w in range(self.step, WIDE + 1, self.step):
            t = target(0, long - w, w, heard[0]) if w <= long else 0
            for start in range(long - 2 * w, -1, -w):
                for i in range(start, start + w):
                    if ups[long - 1 - (2 * start + w - 1 - i)] & 1:
                        t ^= cols[i]
                if start % self.step == 0 and start <= self.clear and self.made(t, start) is not None:
                    ways.append((start, w))
        for start, word in ways:
            got = []
            for b in range(k):
                got.append(self.made(target(b, start, word, heard[b]), start))
                if got[-1] is None:
                    break
            else:
                moved = {i: sum((by >> i & 1) << b for b, by in enumerate(got)) for i in range(start) if cols[i] not in (0, self.every)}
                cuts = cut_by(ups, moved, 0, start, long, self.step, self.twins)
                if cuts is not None:
                    return cuts, word
        return None


def powers(g, long):
    """what a 1 so many places in front of a check adds to it"""
    out = [power(g.bit_length() - 1, g)]
    for _ in range(long + 1):
        out.append(rest(out[-1] << 1, g))
    return out


def moves(side, crc, start, word):
    """how each column in front of repeated words moves a check, None if these do not go together

    a count goes with a length, so nobody can tell its bits from what a first value and a last xor do, returns these too"""
    n, k, g = len(side.rows), crc.bits, crc.g
    cols = columns(side.rows, start)
    sizes, left, back = {}, [], {}
    for e, row in enumerate(side.rows):
        end = len(row) - k
        words = "".join(turn(row[a:a + word]) for a in range(start, end, word)) if word else ""
        r = rest(int(words or "0", 2) << k, g) ^ crc.heard(row)
        if end not in back:
            back[end] = power(start - end, g)
        left.append(times(r, back[end], g))
        sizes[end] = sizes.get(end, 0) | 1 << e
    names = [i for i, c in enumerate(cols) if c not in (0, (1 << n) - 1)]
    counts = [i for i in names if len(sizes) > 1 and solve(list(sizes.values()), [cols[i]])]
    names = [i for i in names if i not in counts]
    if len(names) + len(sizes) > n:
        return None
    got = solve([cols[i] for i in names] + list(sizes.values()), [sum((r >> b & 1) << e for e, r in enumerate(left)) for b in range(k)])
    return got and ({i: sum((by >> j & 1) << b for b, by in enumerate(got)) for j, i in enumerate(names)}, counts)


def cut_by(ups, moved, first, last, long, step, twins={}):
    """cuts bits from first to last into fewest fields which suit all bits that move, a check stands at place `long`

    `twins` holds bits which move together with another, so only what both add up to is known"""
    best, late = {first: (0, ())}, {j: i for i, j in twins.items() if i in moved and j < last}

    def adds(i, a, b):
        """what a bit adds to a check if a field from a to b holds this bit"""
        w = ups[long - b + i - a]
        if i in twins and twins[i] in late:
            return w ^ ups[long - b + twins[i] - a] if a <= twins[i] < b else None
        return w

    for b in range(first + step, last + 1, step):
        for a in range(max(first, b - WIDE), b, step):
            if a in best and all((a <= late[i]) if i in late else moved[i] == adds(i, a, b) for i in range(a, b) if i in moved):
                inside = sum(i in moved for i in range(a, b))
                cost = best[a][0] + (1 if inside in (0, b - a) else 5)      # a field which moves has no still bits
                if b not in best or cost < best[b][0]:
                    best[b] = cost, (*best[a][1], b)
    return best[last][1] if last in best else None


def proved(side, crc, cuts, word):
    """could these cuts fit by chance, never so if each frame which may come was heard"""
    n = spread(side)
    if len(set(side.rows)) == 1 << n:
        return True
    moving = [c not in (0, (1 << len(side.rows)) - 1) for c in columns(side.rows, max(cuts, default=0))]
    ends = sum(any(moving[a:b]) for a, b in zip((0, *cuts), cuts)) + 2 * (word > 0 and not side.each)
    return n * crc.bits - CUT * ends >= PROOF


def spread(*sides):
    """in how many ways frames of one length differ, each tests a crc once"""
    basis = []
    for side in sides:
        first = {}
        for r in side.rows:
            v = int(r, 2) ^ int(first.setdefault(len(r), r), 2)
            for x in basis:
                v = min(v, v ^ x)
            if v:
                basis.append(v)
    return len(basis)


def proof(crc, sides):
    """bits which would have to fit by chance if this crc was wrong, a rare polynomial has to be told first"""
    rare = crc.g ^ 1 << crc.bits not in KNOWN.get(crc.bits, ())
    return (spread(*sides) - rare) * crc.bits


def cuts_for(side, crc, step, flat, low=None):
    """yields ends of fields in front of repeated words, and bits of such a word

    a field with a count starts at its lowest bit if `low`, else ends there"""
    if crc.bits % step or side.base < crc.bits + (not side.each):
        return
    if flat:
        cuts = flat.cuts(crc)
        if cuts and proved(side, crc, *cuts):
            yield cuts
        return
    for start, word in shapes(side, crc.bits, step):
        moved = moves(side, crc, start, word) if start % step == 0 else None
        if moved is None:
            continue
        moved, counts = moved
        ups = powers(crc.g, start)
        if not counts:
            cuts = cut_by(ups, moved, 0, start, start, step)
            if cuts is not None and proved(side, crc, cuts, word):
                yield cuts, word
                return
            continue
        a, b = counts[0] // step * step, (counts[-1] // step + 1) * step
        for x in range(a, (a if low else max(a - 16, 0)) - 1, -step):       # zeros around a count may belong to it
            for y in range(b, (b if low is False else min(b + 16, start)) + 1, step):
                if y - x > WIDE or any(i in moved or side.rows[0][i] == "1" for i in (*range(x, a), *range(b, y))):
                    break
                front, back = cut_by(ups, moved, 0, x, start, step), cut_by(ups, moved, y, start, start, step)
                if front is not None and back is not None and proved(side, crc, (*front, y, *back), word):
                    yield (*front, y, *back), word


# ---- polynomials ----
def alone(side):
    """a polynomial from frames of one length with few bits that change, as a check then is a sum of columns"""
    n = len(side.rows)
    every = (1 << n) - 1
    cols = columns(side.rows, side.base)
    if side.each or sum(c not in (0, every) for c in cols) > n + 12:
        return
    basis, free, tied = [(1, every, 0)], [], {}
    for i, c in enumerate(cols):
        by = 1 << i
        if c in (0, every):
            continue
        for low, v, made in basis:
            if c & low:
                c, by = c ^ v, by ^ made
        if c:
            basis.append((c & -c, c, by))
            free.append(i)
        else:
            tied[i] = by ^ 1 << i
    k = 0
    while side.base - 1 - k in tied:
        k += 1
    if not 3 <= k <= 16 or n - len(free) < 9:       # a count of 1 or 2 has two bits which go together
        return
    for turned in (False, True):
        votes = {}
        rows = [side.base - 1 - j if turned else side.base - k + j for j in range(k)]
        moved = [sum((tied[r] >> i & 1) << k - 1 - j for j, r in enumerate(rows)) if i in free else None for i in range(side.base - k)]
        for m, after in zip(moved, moved[1:]):      # a later bit of a field counts as x times one before it
            if m is not None and after is not None and m >> k - 1:
                g = m << 1 ^ after
                if g & 1:
                    votes[g] = votes.get(g, 0) + 1
        for g in sorted(votes, key=lambda g: -votes[g])[:4]:
            yield Crc(g, turned)


def common(numbers, k):
    g = 0
    for n in numbers:
        g = divisor(g, n)
        if 0 < g.bit_length() <= k:
            return 0
    g //= g & -g if g else 1
    return g if g.bit_length() == k + 1 else 0


def cancelled(vectors):
    """sets of frames whose heads add up to nothing, each as a mask"""
    basis, out = [], []
    for e, h in enumerate(vectors):
        by = 1 << e
        for low, v, made in basis:
            if h & low:
                h, by = h ^ v, by ^ made
        if h:
            basis.append((h & -h, h, by))
        else:
            out.append(by)
    return out


def by_count(side, step):
    """a polynomial from frames of many lengths, all but repeated words cancel in sums of some

    a place counts from where words start, so powers go down and a polynomial comes out turned around"""
    rows, w = list(dict.fromkeys(side.rows)), side.each
    sizes = {n: i for i, n in enumerate(sorted(set(map(len, rows))))}
    for k in range(16, 2, -1):
        for start in (side.base - k, side.base - k - w):
            if k % step or start % step or start < 0:
                continue
            sets = cancelled([int(r[:start] or "0", 2) << len(sizes) | 1 << sizes[len(r)] for r in rows])[:12]
            if len(sets) < 4:
                continue
            words = [r[:start] + "".join(turn(r[a:a + w]) for a in range(start, len(r) - k, w)) + r[-k:] for r in rows]
            for turned in (False, True):
                values = [int(turn(r[start:-k] + (turn(r[-k:]) if turned else r[-k:])), 2) for r in words]
                sums = []
                for some in sets:
                    x = 0
                    for e, v in enumerate(values):
                        x ^= v if some >> e & 1 else 0
                    sums.append(x)
                g = common(sums, k)
                if g:
                    yield Crc(int(f"{g:b}"[::-1], 2), turned)


def by_words(side, step):
    """a polynomial from sums of frames in which all but repeated words cancel"""
    rows, seen = list(dict.fromkeys(side.rows)), {}
    values = [int(r, 2) for r in rows]
    for k in range(16, 2, -1):
        if k % step:
            continue
        for start, word in shapes(side, k, step)[1:]:
            if start not in seen:
                sums = []
                for some in cancelled([int(r[:start] or "0", 2) << 1 | 1 for r in rows])[:9]:
                    x = 0
                    for i, v in enumerate(values):
                        x ^= v if some >> i & 1 else 0
                    sums.append(f"{x:0{side.base}b}")
                seen[start] = sums
            if len(seen[start]) < 4:
                continue
            swapped = [swap(r, (start,) if start else (), word, k) for r in seen[start]]
            for turned in (False, True):
                g = common([int(r[:-k] + turn(r[-k:]) if turned else r, 2) for r in swapped], k)
                if g:
                    yield Crc(g, turned)


def differences(side):
    """how pairs of frames of one length differ, short ones first"""
    first, pairs = {}, []
    for r in side.rows:
        other = first.setdefault(len(r), r)
        if other != r:
            pairs.append(f"{int(other, 2) ^ int(r, 2):0{len(r)}b}")
    return sorted(dict.fromkeys(pairs), key=len)


def few_cuts(pairs, start, step, most):
    """ends of fields in front of a place, with up to `most` cuts between bits that move"""
    alive = [any(p[i] == "1" for p in pairs) for i in range(start)]
    first = alive.index(True) if any(alive) else start
    ends = [p for p in range(first + 1, start) if p % step == 0 and (alive[p - 1] or alive[p])]
    for begin in range(first, max(first - 4, -1), -1):
        for n in range(most + 1 if begin == first else 2):
            for cuts in combinations(ends, n) if begin % step == 0 and start - begin <= WIDE * (n + 1) else ():
                full = tuple(sorted({begin, *cuts, start} - {0}))
                if all(b - a <= WIDE for a, b in zip((begin, *full), full)):
                    yield full


def by_cuts(side, step):
    """a polynomial from pairs of frames of one length, with a few cuts tried one after another"""
    pairs = differences(side)[:9]
    if len(pairs) < 4:
        return
    for k in range(16, 2, -1):
        if k % step:
            continue
        for start, word in shapes(side, k, step)[:1 + (side.each > 0)]:
            for full in islice(few_cuts(pairs, start, step, 2), 500):
                rows = [swap(r, full, word, k) for r in pairs]
                for turned in (False, True):
                    g = common([int(r[:-k] + turn(r[-k:]) if turned else r, 2) for r in rows], k)
                    if g:
                        yield Crc(g, turned)


def guessed(side, crc, step):
    """yields cuts for a crc which another direction told, as frames which are few or much alike leave many of these open"""
    k, pairs = crc.bits, differences(side)
    for start, word in shapes(side, k, step)[:1 + (side.each > 0)] if k % step == 0 and side.base > k and pairs else ():
        for full in islice(few_cuts(pairs, start, step, 3), 12000):
            for r in pairs:
                r = swap(r, full, word, k)
                if rest(int(r[:-k] + turn(r[-k:]) if crc.turned else r, 2), crc.g):
                    break
            else:
                if proved(side, crc, full, word):
                    yield full, word
                    return


class Again:
    """keeps what a generator yields for a next time"""

    def __init__(self, source):
        self.source, self.items = source, []

    def __iter__(self):
        i = 0
        while True:
            if i == len(self.items):
                try:
                    self.items.append(next(self.source))
                except StopIteration:
                    return
            yield self.items[i]
            i += 1


SEEN = {}               # polynomials of some frames, also of these read from their other end or with each bit inverted


def crcs(sides, step, deep):
    """polynomials worth a try"""
    key = step, deep, *(tuple(int(r, 2) ^ int(s.rows[0], 2) for r in s.rows) if len(set(map(len, s.rows))) == 1 else tuple(s.rows) for s in sides)
    if key not in SEEN:
        SEEN[key] = Again(polynomials(sides, step, deep))
    return SEEN[key]


def polynomials(sides, step, deep):
    for side in sides:
        yield from by_count(side, step) if side.each else alone(side)
    if deep and not any(side.each for side in sides):
        for k, polys in sorted(KNOWN.items(), reverse=True):    # large ones fit less by chance
            if k % step == 0:
                for poly in polys:
                    for turned in (False, True):
                        yield Crc(1 << k | poly, turned)
        for side in sides:
            yield from by_words(side, step)
        for side in sides:
            yield from by_cuts(side, step)


def known(sides, step):
    """a crc in order of a line for frames so few or so much alike, that only a polynomial of common use can be told"""
    for k, polys in sorted(KNOWN.items(), reverse=True):
        for crc in [Crc(1 << k | poly, turned) for poly in polys if k % step == 0 for turned in (False, True)]:
            left, some = {}, []
            for s in sides:
                got = lefts(crc, s.rows) if min(map(len, s.rows)) > k and (s.may is None or s.base - k in s.may) else None
                if got and all(left.get(n, v) == v for n, v in got.items()):
                    left.update(got)
                    some.append(s)
            if some and max(map(spread, some)) * k >= PROOF and starts(crc, left):
                return crc, some
    return None


def hopeful(side):
    """may last bits of all frames follow from those in front, as a crc does"""
    if len(set(map(len, side.rows))) > 1:
        return True
    every, last = (1 << len(side.rows)) - 1, 0
    basis, cols = [(1, every)], columns(side.rows, side.base)
    for c in cols:
        for low, v in basis:
            if c & low:
                c ^= v
        last += 1
        if c:
            basis.append((c & -c, c))
            last = 0
    if len(basis) > 8 and all(c in (0, every) for c in cols[-3:]):  # most bits of a crc move with others
        return False
    return last > 2 or len(basis) > len(side.rows) - 4


# ---- all of it ----
class Swapped:
    """a direction with its cuts, and how many ones it may start earlier"""

    def __init__(self, side, cuts, word, ones=0):
        self.side, self.cuts, self.word, self.ones = side, cuts, word, ones

    def left(self, crc, cuts, more):
        return lefts(crc, [swap("1" * more + r, cuts, self.word, crc.bits) for r in self.side.rows])

    def others(self, more, wide, step, k):
        """these cuts behind so many ones, and if `wide` other cuts within bits which never change, or one cut in another place of these"""
        cuts = tuple(c + more for c in self.cuts)
        yield (more,) * (more > 0) + cuts
        side = self.side
        if wide and self.word and not side.each:    # words of a head may be fields of other sizes
            cuts += tuple(range((cuts or (0,))[-1] + self.word, side.base + more - k, self.word))
        still = [True] * more + [c in (0, (1 << len(side.rows)) - 1) for c in columns(side.rows, max(cuts, default=more) - more)]
        places = [p for p in range(step, len(still) if wide else 0, step) if still[p - 1] and still[p]]
        if more and wide and more in places:        # these ones may be a part of a first field
            yield cuts
        elif more:
            cuts = more, *cuts
        for p in places:
            yield tuple(sorted({*cuts} ^ {p}))
        for c in cuts[:-1]:
            if c - more == side.lowest:         # a field with a count starts or ends here
                continue
            a, b = c, c
            while a and still[a - 1]:
                a -= 1
            while b < len(still) and still[b]:
                b += 1
            for p in places:
                if a < p < b and p not in cuts:
                    yield tuple(sorted({*cuts, p} - {c}))


def both(crc, parts, step):
    """a first value and a last xor for all directions, `parts` holds ways to cut each, constant bits may be cut in others"""
    def options(ways, wide):
        some = [(p, cuts, more) for p in ways for more in range(p.ones + 1) for cuts in p.others(more, wide, step, crc.bits)]
        some = [(p, cuts, more, p.left(crc, cuts, more)) for p, cuts, more in some if all(b - a <= WIDE for a, b in zip((0, *cuts), cuts))]
        return [o for o in some if o[3] is not None]

    def pick(asks, says):
        """ways with a simple first value, or else others"""
        plain = None
        for one in asks:
            for last in says:
                left = dict(one[3])
                got = starts(crc, left) if all(left.setdefault(n, v) == v for n, v in (last[3].items() if last else ())) else 0
                if got == 2:
                    return 2, (one, last), left
                if got and not plain:
                    plain = 1, (one, last), left
        return plain

    near = [options(ways, False) for ways in parts]
    got = pick(near[0], near[1] if len(parts) > 1 else [None])
    far = None
    if got and got[0] == 1 and any(p.ones for p in parts[-1]):      # a place where an answer starts may need another cut
        far = options(parts[-1], True)
        more = pick(near[0], far) if len(far) << 4 <= 1 << crc.bits else None
        got = more if more and more[0] == 2 else got
    if not got:
        far = [options(ways, True) for ways in parts]
        got = pick(far[0], far[1] if len(parts) > 1 else [None])
    if not got:
        return None
    starts(crc, got[2])
    return [(o[1], o[0].word, o[2]) for o in got[1] if o]


def find(sides, step, say=None, ones=0, deep=True, near=None, low=None):
    """a crc which takes fields from their other end, returns it, which directions have it, with cuts and words of each, or None

    `say` is an answer which may start so many ones earlier, `near` takes crcs with no first value for both directions, `low` tells an order of bits"""
    if any(s.may is not None for s in sides):           # parity bits have shown all fields
        return known_cuts(sides, step)
    flat = [None if len(set(map(len, s.rows))) > 1 else Flat(s, step) for s in sides]
    tried, best = set(), None
    for crc in crcs(sides, step, deep):
        if (crc.g, crc.turned) in tried:
            continue
        tried.add((crc.g, crc.turned))
        parts = [(side, [Swapped(side, *way, ones if side is say and len(sides) > 1 else 0) for way in cuts_for(side, crc, step, f, low)])
                 for side, f in zip(sides, flat)]
        if any(ways for _, ways in parts):
            parts = [(side, ways or [Swapped(side, *way, ones if side is say else 0) for way in guessed(side, crc, step)]) for side, ways in parts]
        parts = [(side, ways) for side, ways in parts if ways]
        cuts = parts and both(crc, [ways for _, ways in parts], step)
        if cuts:
            some = [side for side, _ in parts]
            sure = proof(crc, some)
            if len(some) == len(sides) or sure > 60:
                return crc, some, cuts
            if not best or sure > best[0]:      # few answers fit many a crc, so one which suits both directions may follow
                best = sure, (crc, some, cuts)
        elif near is not None and len(parts) > 1:
            near.append(crc)
    return best and best[1]


def known_cuts(sides, step):
    """a crc of both directions if there is one, else of one, few frames of one direction may not tell a polynomial"""
    for k in range(16, 2, -1):
        some = [s for s in sides if k % step == 0 and s.may is not None and s.base - k in s.may]
        cuts = [tuple(sorted(p for p in s.may if 0 < p <= s.base - k)) for s in some]
        rows = [[swap(r, c, s.each, k) for r in s.rows] for s, c in zip(some, cuts)]
        crcs = [crc_of(one, [k]) for one in rows]
        for pick in [range(len(some)), *[[n] for n in range(len(some))] * (len(some) > 1)]:
            for found in filter(None, [crcs[n] for n in pick]):
                left, fits = {}, True
                for n in pick:
                    got = lefts(found, rows[n])
                    fits &= got is not None and all(left.setdefault(i, v) == v for i, v in got.items())
                if fits and starts(found, left):
                    return found, [some[n] for n in pick], [(cuts[n], some[n].each, 0) for n in pick]
    return None
