#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns bits of many frames into lines send, reply, check and parity of our language"""

from checks import Crc, Sums, crc_of, divisor, lefts, starts, sums_of
from cut import Plan, Range, cut_anew, settle
from rule import Side, Unknown, added, columns, counted, links, number, parted, recalled, tails, unparity, WIDE
import turned


class Found:
    """what was found, and how many bits nothing explains, fewer are better"""

    def __init__(self, send, reply, check, odd, low, moved, free, checks, loose):
        self.send, self.reply, self.check, self.odd, self.low, self.moved, self.free = send, reply, check, odd, low, moved, free
        self.checks = checks            # how many of both directions have a check
        self.loose, self.sure = loose, False    # columns a rule is missing for, and if checks cover all that moves
        self.done = False               # is there nothing left which a check could explain
        self.back = 0                   # how many bits a lead has to give back

    @property
    def rank(self):
        return self.free, -self.checks

    def lines(self):
        out = [f"order   {'low' if self.low else 'high'}"]
        if self.odd is not None:
            out.append(f"parity  {'odd' if self.odd else 'even'}")
        out.append("send    " + " ".join(map(str, self.send)))
        if self.reply:
            out.append("reply   " + " ".join(["after {after}", *map(str, self.reply)]))
        if self.check:
            out.append("check   " + self.check)
        return out


CRCS, SUMS, TURNED = 0, 1, 2            # a crc in order of a line, a sum or an xor, a crc which takes each field from its other end


def varied(rows):
    return len(set(rows)) > 1


def crc_for(ask, say, step, ones, sizes):
    """a crc of requests, of answers or of both, returns it, which have it, and how many ones an answer starts earlier"""
    found = [crc_of(s.rows, sizes) for s in (ask, say) if s and varied(s.rows)]
    found = [c for c in found if c]
    if len(found) == 2 and found[0].g != found[1].g and found[0].turned == found[1].turned:
        g = divisor(found[0].g, found[1].g)
        if 8 <= g < 1 << 17 and g & 1:
            found.insert(0, Crc(g, found[0].turned))
    for c in found:
        if c.bits % step:
            continue
        sides = [s for s in (ask, say) if s and varied(s.rows) and min(map(len, s.rows)) >= c.bits
                 and (s.may is None or s.base - c.bits in s.may) and lefts(c, s.rows) is not None]
        while sides:
            for more in range(ones + 1 if say in sides else 1):
                left, fits = {}, True
                for s in sides:
                    for n, v in lefts(c, ["1" * (more if s is say else 0) + r for r in s.rows]).items():
                        fits &= left.setdefault(n, v) == v
                if fits and starts(c, left):
                    return c, sides, more
            sides = sides[:-1]
    return None


def sides_of(asks, says, low, odd, tail, most=1, level=0):
    """both directions without parity bits, and a count if frames differ in length, yields up to `most` ways for each"""
    count = counted(asks, says or [""] * len(asks), low)
    ways = []
    for i, rows in enumerate((asks, says)):
        each, base = (count.each[i], count.base[i]) if count else (0, len(rows[0]) if rows else 0)
        values = count.values if count else [0] * len(asks)
        if not rows:
            ways.append([None])
        elif odd is None:
            ways.append([Side(rows, each, base, values)])
        else:
            ends = tails(rows, odd) if tail else ()
            ways.append(list(unparity(rows, each, base, values, odd, tail if tail in ends else 0, low, most)))
            for side in ways[-1]:
                side.ends = ends
    if most > 1:                        # keep cuts which suit a check
        good = [[s for s in way if s and tail in s.ends and checked(s, low, tail - 1, level)] for way in ways]
        if not any(good):
            return
        ways = [g or way for g, way in zip(good, ways)]
    for a, b in sorted(((a, b) for a in range(len(ways[0])) for b in range(len(ways[1]))), key=sum):
        ask, say = ways[0][a], ways[1][b]
        yield ask, say, counted(ask.rows, say.rows if say else [""] * len(asks), low) if count and odd is not None else count


def checked(side, low, size, level):
    """does a check of so many bits suit these cuts"""
    c = crc_of(side.rows, [size])
    if c and lefts(c, side.rows) is not None:
        return True
    if level == CRCS:
        return False
    return (next(sums_of(side, low, sizes=[size]), None) if level == SUMS else turned.known_cuts([side], 1)) is not None


def zeros(asks, count, before):
    """how many zeros of a lead belong to a count behind it"""
    if not count or any("1" in q[:count.at] for q in asks):
        return 0
    n = 0
    while n < 8 - count.at and before(n + 1) and set(before(n + 1)) == {"0"}:
        n += 1
    return n


def front(asks, says, count, odd, before, least):
    """how many bits of a lead belong to a first word, so all words have a right parity bit, None if this cannot be"""
    sides = []
    for i, rows in enumerate((asks, says)):
        if rows:
            shape = (count.each[i], count.base[i], count.values) if count else (0, len(rows[0]), [0] * len(rows))
            sides.append([rows, *shape, odd, [0, *tails(rows, odd)]])
    for s in sides:
        s[-1] = parted(*s, "", True)
        if not s[-1]:
            return None
    for n in range(least, WIDE + 1):
        bits = before(n) if n else ""
        if bits is not None and all(parted(*s, bits) for s in sides):
            return n
    return None


def explain(asks, says, low, step=1, ones=0, words=True, level=0, before=lambda n: None):
    """tries frames with and without a parity bit behind each word, returns what leaves fewest bits unexplained

    `level` tells which checks to look for, `before` gives bits all frames have in front if a lead ends n bits earlier"""
    best, why = None, None
    count = counted(asks, says or [""] * len(asks), low)
    least = 0 if low else zeros(asks, count, before)

    def longer(n):
        bits = before(n) if n else ""
        return [bits + q for q in asks], says and [bits + a for a in says]

    tries = [(None, 0, least, *longer(least))]
    for odd in (0, 1) if words else ():
        n = front(asks, says, count, odd, before, least)
        if n is not None:
            rows = longer(n)
            ends = {x for r in rows if r and varied(r) for x in tails(r, odd)}
            tries += [(odd, x, n, *rows) for x in [0] + sorted(ends)]
    need = sum(bool(rows) and varied(rows) for rows in (asks, says))
    for most in (1, 40):                # constant bits may be cut into words in more than one way
        for odd, tail, back, *rows in tries:
            if most > 1 and not tail:
                continue
            try:
                for n, sides in enumerate(sides_of(*rows, low, odd, tail, most, level)):
                    if n == 400:
                        break
                    try:
                        found = whole(*sides, low, step, ones, odd, tail - 1 if odd is not None else None, level)
                    except Unknown as e:
                        why = why or e
                        continue
                    if best is None or found.rank < best.rank:
                        best = found
                        best.back = back
                    if found.checks == need:
                        break
            except Unknown as e:
                why = why or e
        if best and best.checks == need:
            break
    if best is None:
        raise why or Unknown("no rule fits")
    best.done = not count and not best.loose and best.free <= len(asks) * (len(asks) - 8)
    best.sure = best.checks == need > 0 and not best.loose and " poly 0x1 " not in f"{best.check} "     # such a crc is an xor
    return best


def whole(ask, say, count, low, step, ones, odd, size, level):
    """one description of all frames, with a check of `size` bits if parity bits tell how long it is"""
    tries, why = [], None

    def attempt(check, sides, more=0):
        nonlocal why
        for side in (ask, say):
            if side:
                side.check = check.bits if side in sides else 0
        before = say and (say.rows, say.base)
        if more:
            forward(say, more)
        must = [s and s.must for s in (ask, say)]
        for sharp in (False, True) if isinstance(check, Sums) else (False,):
            if sharp:                       # fields may end where a sum says so
                for s in sides:
                    one = next(sums_of(s, low, step, sizes=[check.bits], kinds=[check.kind]), None)
                    s.must = s.must | {p for p in one.cuts if p < s.head} if one else s.must
            try:
                span = Range(ask, count, low, step, 0) if count else None
                tries.append(build(ask, say, span, low, step, odd, check, more))
                break
            except Unknown as e:
                why = why or e
        for s, m in zip((ask, say), must):
            if s:
                s.must = m
        if more:
            say.rows, say.base = before
        return tries

    varying = [s for s in (ask, say) if s and varied(s.rows)]
    if size is None or size > 0:
        sizes = range(16, 2, -1) if size is None else [size]
        got = crc_for(ask, say, step, ones, sizes)
        if got and attempt(*got) and len(got[1]) == len(varying):
            if got[0].g != 1 << got[0].bits | 1:
                return tries[-1]            # an xor of whole pieces looks like a crc as well
        if level == TURNED and (len(got[1]) if got else 0) < len(varying):
            got = turned.known(varying, step)
            if got and attempt(*got) and len(got[1]) == len(varying) and not tries[-1].loose:
                return tries[-1]
            got = turned.find(varying, step)
            if got:
                crc, sides, cuts = got
                crc.swapped = True
                for side, (ends, word) in zip(sides, cuts):
                    side.must = {*ends, *range(ends[-1] if ends else 0, side.base - crc.bits + 1, word or WIDE * 99)}
                    side.may = {0} | side.must
                if attempt(crc, sides):
                    return tries[-1]
        for side in varying if level == SUMS else ():
            for got in sums_of(side, low, step, sizes=sizes):
                if len(varying) == 2:
                    for more in range(ones + 1):
                        if attempt(got, varying, more):
                            return tries[-1]
                attempt(got, [side])
                if len(varying) == 1 and tries:
                    return tries[-1]
    if not tries or min(t.free for t in tries) > 0:
        attempt(None, [])
    if not tries:
        raise why
    return min(tries, key=lambda t: t.free)


def forward(side, more):
    """an answer starts earlier, with bits which look like rest"""
    side.rows = ["1" * more + r for r in side.rows]
    side.base += more
