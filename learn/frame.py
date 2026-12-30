#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns bits of many frames into lines send, reply, check and parity of our language"""

import re
from collections import Counter
from copy import copy
from itertools import islice
from math import log2

from checks import Crc, Sums, crc_of, crc_of_few, divisor, lefts, rest, starts, sums_of
from cut import Item, Plan, Range, cut_anew, grouped, packed, settle
from rule import ORPHAN, PLACES, WIDE, Side, Unknown, Words, added, columns, counted, even, hopeless, links, number, parted, recalled, tails, unparity
import turned


class Found:
    """what was found, and how many bits nothing explains, fewer are better"""

    def __init__(self, send, reply, check, odd, low, moved, free, checks, loose):
        self.send, self.reply, self.check, self.odd, self.low, self.moved, self.free = send, reply, check, odd, low, moved, free
        self.checks = checks            # how many of both directions have a check
        self.loose, self.sure = loose, False    # columns a rule is missing for, and if checks cover all which moves
        self.done = False               # is there nothing left which a check could explain
        self.back = 0                   # how many bits a lead has to give back
        self.over = 0, 0                # how many bits which look like rest follow a request and an answer
        self.heard = 0, None            # a lowest and a highest count heard
        self.new = 0                    # bits of memory which were heard once
        self.proof = 0                  # bits which would fit by chance if its check was wrong
        self.bare = False               # requests hold no check for sure, so answers will hardly have one
        self.price = 0                  # how odd its words are, if these have a parity bit
        self.crc = None                 # a crc and how many bits of data all requests have, None if these are of more than one length
        self.apart = False              # would a check of both directions need two numbers to start with
        self.half = False               # have only requests a sum, whose last bits may have looked like rest
        self.lone = False               # is only one bit of a check in answers alone ever new, as a last edge may look like this

    @property
    def chance(self):
        """may a crc fit by chance, as so few frames differ"""
        return self.check.startswith("crc") and self.proof < 10

    @property
    def proven(self):
        """does a check of all requests fit too many frames for chance"""
        return "check" in self.send and self.proof > 60 and not self.loose and not self.turns

    @property
    def weak(self):
        """is this check a factor of many crcs, one of which may explain more"""
        return self.check.startswith("xor 4")

    @property
    def turns(self):
        """is this check only an xor of whole pieces, as a copy of one word looks like this too"""
        kind, k, *more = (self.check or "none 0").split()
        return kind == "crc" and folds(1 << int(k) | int(more[1], 16))

    @property
    def odd_sum(self):
        """has it a sum of a rare size, whose last bits may have looked like rest"""
        kind, k, *_ = (self.check or "none 8").split()
        return kind in ("sum", "xor") and int(k) not in USUAL

    @property
    def rank(self):
        return self.free, 0.1 if self.lone else -self.checks * (0.1 if self.turns else 1)

    @property
    def alike(self):
        """checks which say no other for any request"""
        return [self.check, *(line(c, c.init, self.low) for c in (self.crc[0].alike(self.crc[1]) if self.crc else ()))]

    def shorter(self, step):
        """a copy with fewer fields, None if there is none, as parity bits and some checks tell where fields end"""
        send, reply = ([i for i in side if i != "check"] for side in (self.send, self.reply))
        kind, k, *more = (self.check or "crc 0").split()
        solid = self.odd is not None or self.check and kind == "crc" and ("refin" in more) != self.low
        if solid and not any(i.times for i in send):    # one more repeated word keeps all these ends
            return None
        got = packed(send, reply, self.low, step, 0 if kind == "crc" else int(k))
        if not got:
            return None
        out = copy(self)
        out.send, out.reply = (new + ["check"] * ("check" in old) for new, old in zip(got, (self.send, self.reply)))
        return out

    def sooner(self, step):
        """a copy whose place ends in front of bits which tell nothing, so our chip has more time to answer, None if there is none"""
        n = next((n for n, i in enumerate(self.send) if i != "check" and i.name == "place"), None)
        kind, _, *more = (self.check or "crc 0").split()
        if step > 1 or n is None or not self.low or self.send[n].bits <= PLACES or self.odd is not None:
            return None
        if kind != "crc" or self.check and "refin" not in more:
            return None
        if any(i != "check" and re.match(r"place\b", i.src) for i in self.reply):
            return None
        out = copy(self)
        out.send = [*self.send[:n], Item("place", PLACES), Item("any", self.send[n].bits - PLACES), *self.send[n + 1:]]
        return out

    def wide(self, step):
        """a copy with free bits in words of 16 bits, as a host then moves few words, None if few bits are free or cuts matter"""
        kind, _, *more = (self.check or "crc 0").split()
        if self.odd is not None or kind != "crc" or self.check and ("refin" in more) != self.low:
            return None
        used = " ".join(i.src for i in self.reply if i != "check")
        best, a = (0, 0, 0), 0
        for b, i in enumerate([*self.send, "check"]):
            if i == "check" or i.value is not None or "count" in i.times or not (i.name.startswith("any") or i.times) or re.search(rf"\b{i.name}\b", used):
                best, a = max(best, (sum(x.bits * int(x.times[1:] or 1) for x in self.send[a:b]), a, b)), b + 1
        bits, a, b = best
        w = 16 // step * step
        n, left = divmod(bits, w) if w else (0, 0)
        if n < 2 or any(i != "check" and i.times for i in self.send[:a] + self.send[b:]):
            return None
        out = copy(self)
        out.send = [*self.send[:a], *[Item("any", left)] * (left > 0), Item("word", w, f"*{n}"), *self.send[b:]]
        return out

    def broad(self):
        """a copy with several repeated words in one, so a host moves fewer tokens, None if a rule tells where words end"""
        kind, k, *more = (self.check or "crc 0").split()
        n = next((n for n, i in enumerate(self.send) if i != "check" and re.fullmatch(r"\*\d+", i.times)), None)
        if n is None or self.odd is not None or self.check and kind == "crc" and ("refin" in more) != self.low:
            return None
        word = self.send[n]
        times, back = int(word.times[1:]), [i for i in self.reply if i != "check" and re.match(rf"{word.name}\b", i.src)]
        if kind != "crc" and word.bits % int(k) or any("+" in i.src or i.times != word.times for i in back):
            return None
        ways = [(-(-word.bits * m // 16) * times // m, m) for m in range(1, WIDE // word.bits + 1) if times % m == 0]
        m = min(ways)[1]
        if m == 1:
            return None

        def wider(i):
            head, _, x = i.src.partition("^")
            x = sum(int(x or 0) << word.bits * t for t in range(m))
            return Item(i.name, i.bits * m, f"*{times // m}", src=f"{head}^{x}" if x else head)

        out = copy(self)
        out.send = [wider(i) if i is word else i for i in self.send]
        out.reply = [wider(i) if i in back else i for i in self.reply]
        return out

    def once(self):
        """a copy with a word of an answer said as repeated once, as our compiler gives such words a thread, None if there is none"""
        fields = [i for i in self.reply if i != "check"]
        word = next((i for i in fields if i.name == "got"), None)
        if word is None or any(i.times for i in fields):
            return None
        out = copy(self)
        out.reply = [Item(i.name, i.bits, "*1", src=i.src) if i is word else i for i in self.reply]
        return out

    def forms(self, step):
        """ways to write all this, shortest first"""
        return [x for x in (self, self.shorter(step), self.wide(step), self.broad(), self.sooner(step), self.once()) if x]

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


APART = "requests and answers start their check with different numbers"
CRCS, SUMS, TURNED = 0, 1, 2            # a crc in order of a line, a sum or an xor, a crc which takes each field from its other end
ALWAYS = None, 0, 1                     # parities worth a try, none, even and odd
EARLY = 12              # so many ones may stand in front of an answer
USUAL = 4, 8, 16        # bits of a sum in most protocols
MOST, ALL = 60, 600     # sums of few frames fit in many ways, so many get a try, for one way to cut frames and for all ways


def folds(g):
    """is a crc with this polynomial an xor of pieces, or held by one, as a power of x + 1 is by pieces of 4, 8 or 16 bits"""
    k = g.bit_length() - 1
    return g in (1 << k | 1, sum(1 << i for i in range(k + 1) if i & k == i))


def varied(rows):
    return len(set(rows)) > 1


def shifted(rows):
    """does a last bit never change while many others do, no crc ends like this"""
    if len({r[-1:] for r in rows}) > 1:
        return False
    basis, first = [], int(rows[0] or "0", 2)
    for r in rows:
        v = int(r or "0", 2) ^ first
        for b in basis:
            v = min(v, v ^ b)
        if v:
            basis.append(v)
    return len(basis) > 6


def crc_for(ask, say, step, ones, sizes):
    """a crc of requests, of answers or of both, returns it, which have it, and how many ones an answer starts earlier"""
    ones = min(ones, EARLY)
    both = [s for s in (ask, say) if s and varied(s.rows) and not shifted(s.rows)]
    found = [c for c in [crc_of(s.rows, sizes) for s in both] if c]
    if len(found) == 2 and found[0].g != found[1].g and found[0].turned == found[1].turned:
        g = divisor(found[0].g, found[1].g)
        if 8 <= g < 1 << 17 and g & 1:
            found.insert(0, Crc(g, found[0].turned))
    if not found:
        found = [c for c in [crc_of_few([s.rows for s in some], sizes) for some in ([both] * (len(both) > 1) + [[s] for s in both])] if c]
    for c in found:
        if c.bits % step:
            continue
        sides = [s for s in both if min(map(len, s.rows)) >= c.bits
                 and (s.may is None or s.base - c.bits in s.may) and lefts(c, s.rows) is not None]
        while sides:
            known, plain = [(s is say, lefts(c, s.rows)) for s in sides], None
            for more in range(ones + 1 if say in sides else 1):
                left, fits = {}, True
                for late, some in known:
                    for n, v in some.items():
                        if late and more:       # ones in front of a frame add one number to all of one length
                            n, v = n + more, v ^ rest((1 << more) - 1 << n + c.bits, c.g)
                        fits &= left.setdefault(n, v) == v
                got = starts(c, left) if fits else 0
                if got == 2:
                    return c, sides, more
                if got and not plain:
                    plain = more, left
            if plain:                       # no place where an answer may start gives a simple first value
                starts(c, plain[1])
                return c, sides, plain[0]
            sides = sides[:-1]
    return None


def total(rows):
    return sum(map(len, rows))


def moving(count, asks):
    """columns of a count"""
    return set(columns([q[count.at:count.at + count.bits] for q in asks], count.bits)) if count else set()


def shape(count, rows, i):
    """bits for each word and without words of one direction, and how many words each frame has"""
    if count and count.each[i]:
        return count.each[i], count.base[i], count.values
    return 0, len(rows[0]), count.values if count else [0] * len(rows)


def sides_of(asks, says, low, odd, tail, most=1, level=0):
    """both directions without parity bits, and a count if frames differ in length, yields up to `most` ways for each"""
    count = counted(asks, says or [""] * len(asks), low)
    ways = []
    for i, rows in enumerate((asks, says)):
        each, base, values = shape(count, rows, i) if rows else (0, 0, [])
        if not rows:
            ways.append([None])
        elif odd is None:
            ways.append([Side(rows, each, base, values)])
        else:
            sizes = [tail, 0] if tail and tail in tails(rows, odd) else [0]     # one direction may have no check
            ways.append([])
            for size in sizes:
                solid = (count.at, count.at + count.bits) if count and not i else None
                for side in unparity(rows, each, base, values, odd, size, low, most, solid, moving(count, asks)):
                    side.ends = size
                    ways[-1].append(side)
    pairs = sorted(((a, b) for a in range(len(ways[0])) for b in range(len(ways[1]))), key=sum)
    if most > 1:                        # keep cuts which suit a check
        good = [[(s, fits) for s in way if s and s.ends for fits in [checked(s, low, tail - 1, level)] if fits] for way in ways]
        if not any(good):
            return
        ways = [[s for s, _ in g] or way for g, way in zip(good, ways)]
        pairs = sorted(((a, b) for a in range(len(ways[0])) for b in range(len(ways[1]))), key=sum)
        if all(good):                   # a sum starts with one number in both directions
            pairs = [(a, b) for a, b in pairs if good[0][a][1] & good[1][b][1]] or pairs
    for a, b in pairs:
        ask, say = ways[0][a], ways[1][b]
        yield ask, say, counted(ask.rows, say.rows if say else [""] * len(asks), low) if count and odd is not None else count


def checked(side, low, size, level):
    """which checks of so many bits suit these cuts, a set of names for what both directions have to agree on"""
    c = crc_of(side.rows, [size]) or crc_of_few([side.rows], [size])
    if c and lefts(c, side.rows) is not None:
        return {"crc"}
    if level == CRCS:
        return set()
    if level == SUMS:
        return {(one.kind, one.minus, one.init) for one in sums_of(side, low, sizes=[size])}
    return {"crc"} if turned.known_cuts([side], 1) else set()


def zeros(asks, count, before):
    """how many zeros of a lead belong to a count behind it"""
    if not count or any("1" in q[:count.at] for q in asks):
        return 0
    least = 0
    for n in range(1, 13 - count.at):           # some bits of a lead may be stuffed ones
        bits = before(n) or "1"
        if "1" not in bits and len(bits) <= 8 - count.at:
            least = n
    return least


def front(asks, says, count, odd, low, before, least, spare, tailed, most=WIDE):
    """how many bits of a lead belong to a first word, so all words have a right parity bit, None if this cannot be

    also how many bits follow frames whose last word never changes, as these may look like rest, and a price of all words
    but a last one, which may be a check if `tailed`"""
    def words(i, rows, k):
        long = [r + spare[2 * i] * k for r in rows]
        if len(rows) == 1:
            return Words(long, 0, len(long[0]), [0], odd, [0], low)
        return Words(long, *shape(count, long, i), odd, [0, *(tails(long, odd) if tailed else [])], low, moving(count, asks))

    sides = [(i, rows, min(spare[2 * i + 1], WIDE)) for i, rows in enumerate((asks, says)) if rows]
    still = [not varied(rows) and room > 0 and not (count and count.each[i]) for i, rows, room in sides]
    some = [[words(i, rows[:1], k) for k in range(room + 1)] if one else [words(i, rows, 0)] for one, (i, rows, room) in zip(still, sides)]

    def fits():
        best = None
        for n in range(least, most + 1):
            bits = before(n) if n else ""
            if bits is None:
                continue
            got = [next(((k, c) for k, s in enumerate(ways) for c in [s.first(bits)] if c is not None), None) for ways in some]
            if None not in got:
                cost = sum(c for _, c in got)
                if best is None or cost < best[0]:
                    best = cost, n, (*[k for k, _ in got], 0)[:2]
        return best and (*best[1:], best[0])

    got = fits()
    if not got:                         # words with parity bits add up to nothing, so what may be hidden is a constant end
        for ways, one, (i, rows, room) in zip(some, still, sides):
            if not one and room and not (count and count.each[i]) and even(columns(rows, len(rows[0])))[-1] in (0, (1 << len(rows)) - 1):
                ways += [words(i, rows, k) for k in range(1, min(room, 12) + 1)]
        got = fits() if any(len(ways) > 1 and not one for ways, one in zip(some, still)) else None
    return got


def early(asks, says, count, odd, low, ones, most):
    """how many ones an answer may start earlier, so all its words have a right parity bit, up to `most` ways, likely ones first"""
    if not says or not ones:
        return [0]
    words, same = Words(says, *shape(count, says, 1), odd, [0, *tails(says, odd)], low), as_sent(asks, says)
    got = [(k != same, cost, k) for k in range(min(ones, EARLY) + 1) for cost in [words.first("1" * k, True)] if cost is not None]
    return [k for *_, k in sorted(got)[:most]]


def as_sent(asks, says):
    """how many ones stand in front of all bits with which an answer starts, if a request holds these bits as well"""
    qs, cs = (columns(rows, min(map(len, rows))) for rows in (asks, says))
    every = (1 << len(asks)) - 1
    i = next((i for i, c in enumerate(cs) if c not in (0, every)), None)
    j = qs.index(cs[i]) if i is not None and cs[i] in qs else -1
    if i is None or j < i or qs[j - i:j] != cs[:i]:
        return None
    at = j - i
    while at and qs[at - 1] == every:
        at -= 1
    return j - i - at


def one_answer(asks, says):
    """does one request always get one answer"""
    first = {}
    return not says or all(first.setdefault(q, a) == a for q, a in zip(asks, says))


def explain(asks, says, *how, **more):
    """`explained` without exchanges heard again and again, as these tell nothing new"""
    seen, keep = Counter(), []
    if not one_answer(asks, says):
        raise Unknown("one request gets more than one answer")
    for i, pair in enumerate(zip(asks, says or asks)):
        seen[pair] += 1
        if seen[pair] < 4:
            keep.append(i)
    found = explained([asks[i] for i in keep], says and [says[i] for i in keep], *how, **more)
    found.free = found.free * len(asks) / len(keep)
    return found


def explained(asks, says, low, step=1, ones=0, words=ALWAYS, level=0, room=None, before=lambda n, never=False: None, spare=("", 0, "", 0), budget=ALL):
    """tries frames with and without a parity bit behind each word, returns what leaves fewest bits unexplained

    `words` holds which parities get a try, None is a word without such a bit, `level` tells which checks to look for, `room` how many bits of an exchange fit a tape,
    `before` gives bits all frames have in front if a lead ends n bits earlier,
    `spare` a bit which looks like rest and how many of these may follow, for requests and for answers, `budget` how many sums get a try"""
    best, why = None, None
    count = counted(asks, says or [""] * len(asks), low)
    least = 0 if low else zeros(asks, count, before)
    short = least and before(least, True) and Range(Side(asks, count.each[0], count.base[0], count.values), count, low, step, 0, room).wish >> count.at + count.bits

    def longer(n, over=(0, 0)):
        bits = before(n) if n else ""
        return [rows and [bits + r + fill * k for r in rows] for rows, fill, k in zip((asks, says), spare[::2], over)]

    backs = list(dict.fromkeys([least, 0] if short else [0, least]))    # zeros go to a count if its field is too short for what may come
    if level == TURNED:                 # a check which turns a count around tells how many
        backs += range(1, least)
    tries = [(None, 0, 0, n, 0, *longer(n)) for n in backs if None in words]
    for odd in (x for x in words if x is not None):
        for tailed in False, True:
            some = [front(asks, None if ones else says, count, odd, low, before, n, spare, tailed) for n in backs]
            some += [front(asks, None if ones else says, count, odd, low, before, n, spare, tailed, n) for n in range(least * (level == TURNED))]
            for n, over, cost in dict.fromkeys(x for x in some if x):
                for k in early(asks, says, count, odd, low, ones, 3 if level else 99):
                    rows = longer(n, over)
                    if k:
                        rows = rows[0], ["1" * k + a for a in rows[1]]
                    ends = {x for r in rows if r and varied(r) for x in tails(r, odd)} if tailed else [0]
                    tries += [(odd, x, cost, n, k, *rows) for x in sorted(ends, reverse=True)]
    need = sum(bool(rows) and varied(rows) for rows in (asks, says))
    left = iter(range(budget))
    split, near = [], []                # parities whose sums, and crcs, which start with one number in requests and another in answers
    rounds = [(1, tries), (40, [t for t in tries if t[1]])]     # constant bits may be cut into words in more than one way
    for most, some in rounds:
        for odd, tail, cost, back, more, *rows in some:
            try:
                for n, sides in enumerate(sides_of(*rows, low, odd, tail, most, level)):
                    if n == 60:
                        break
                    try:
                        fits = room and room * sum(total(s.rows) for s in sides[:2] if s) / sum(map(total, filter(None, rows)))
                        found = whole(*sides, low, step, 0 if odd is not None else ones, odd, tail - 1 if odd is not None else None, level, fits, left, spare, near)
                    except Unknown as e:
                        why = why or e
                        if odd is not None and str(e) == APART:
                            split.append((odd, tail))
                        continue
                    found.moved += more
                    if odd is not None and found.apart:
                        split.append((odd, tail))
                    odds = sum(s.price + s.last * ("check" not in f) for s, f in zip(sides, (found.send, found.reply)) if s)
                    if best is None or (*found.rank, odds) < (*best.rank, best.price):
                        best = found
                        best.back, best.price = back, odds
                        best.over = tuple(len(r[0]) - len(t[0]) - back - k + n if r else 0 for r, t, k, n in zip(rows, (asks, says), (0, more), found.over))
                    if found.checks == need and not found.loose:
                        break
            except Unknown as e:
                why = why or e
        if best and best.checks == need and not best.loose:
            break
        if some is tries and level == SUMS and best and best.odd is None and "check" in best.reply and "check" not in best.send:    # a lead may have cut a first field
            rounds.insert(1, (1, [(None, 0, 0, n, 0, *longer(n)) for n in range(1, WIDE // 2 + 1) if n not in backs and before(n)]))
        if some is tries and near and asks[0][0] != says[0][0] and len({r[0] for r in asks}) == len({r[0] for r in says}) == 1:
            rounds.insert(1, (1, [(None, 0, 0, n, 0, *longer(n)) for n in range(1, WIDE // 2 + 1) if n not in backs and before(n)]))
        if some is tries and level == SUMS and split and not ones:
            got = [(odd, tail, front(asks, says, count, odd, low, before, n, spare, True, n)) for odd, tail in dict.fromkeys(split) for n in range(1, WIDE // 2 + 1)]
            rounds.append((40, [(odd, tail, x[2], x[0], 0, *longer(*x[:2])) for odd, tail, x in got if x]))
    if best is None:
        raise why or Unknown("no rule fits")
    best.done = best.bare or not (count or best.loose or best.new or best.chance or alone(best)) and best.free <= len(asks) * (len(asks) - 8)
    full = "check" in best.send and not any(getattr(i, "src", "") == "memory[place]" for i in best.reply)    # an answer may have no check
    best.sure = (best.checks == need > 0 or full) and not (best.loose or best.turns or best.chance)
    best.half = level == SUMS and "check" in best.send and bool(best.reply) and "check" not in best.reply
    return best


def alone(found):
    """does a request end in a check and its answer in a number which may be one too"""
    return "check" in found.send and bool(found.reply) and found.reply[-1] != "check" and found.reply[-1].value is None


def whole(ask, say, count, low, step, ones, odd, size, level, room, left, spare, near):
    """one description of all frames, with a check of `size` bits if parity bits tell how long it is, `near` takes crcs which almost fit"""
    if any(s and s.each > WIDE for s in (ask, say)):
        raise Unknown(f"a repeated word has more than {WIDE} bits")
    if say and size is None and hopeless(ask, say, low):
        raise Unknown(ORPHAN)
    tries, why, apart = [], None, []

    def attempt(check, sides, more=0):
        """a description with this check, or None"""
        nonlocal why
        for side in (ask, say):
            if side:
                side.check = check.bits if side in sides else 0
        before, found, span = say and (say.rows, say.base), None, None
        if more:
            forward(say, more)
        must = [s and s.must for s in (ask, say)]
        ways = [(False, False), (True, False), (False, True)] if isinstance(check, Sums) else [(False, False)]
        for sharp, tight in ways:
            if tight and not (count and span and span.grown):
                break
            if sharp:                       # fields may end where a sum says so
                for s in sides:
                    one = next(sums_of(s, low, step, sizes=[check.bits], kinds=[check.kind]), None)
                    s.must = s.must | {p for p in one.cuts if p < s.head} if one else s.must
            for s, m in zip((ask, say), must if tight else ()):
                if s:
                    s.must = m
            try:
                span = Range(ask, count, low, step, 0, room, tight) if count else None
                found = build(ask, say, span, low, step, odd, check, more)
                tries.append(found)
                break
            except Unknown as e:
                why = why or e
                apart.append(str(e) == APART)
        for s, m in zip((ask, say), must):
            if s:
                s.must = m
        if more:
            say.rows, say.base = before
        return found

    def later(check, side):
        """highest bits of a sum may never move and look like rest, so frames of another direction end later than they seem to"""
        for other, fill, room in zip((ask, say), spare[::2], spare[1::2]):
            if other is side or other not in varying or size is not None:
                continue
            before = other.rows, other.base
            for n in range(1, min(room, check.bits - 2) + 1):
                other.rows, other.base = [r + fill * n for r in before[0]], before[1] + n
                found = next(sums_of(other, low, step, sizes=[check.bits], kinds=[check.kind]), None) and attempt(check, varying)
                other.rows, other.base = before
                if found:
                    found.over = (n, 0) if other is ask else (0, n)
                    return found
        return None

    def usual(check, side):
        """highest bits of a sum may look like rest, so one of odd size was cut short if it fits a common size as well"""
        goal = next((n for n in USUAL if n >= check.bits), 0)
        if goal == check.bits or not goal or size is not None or step > 1:
            return None
        before, over, one = [s and (s.rows, s.base) for s in (ask, say)], [0, 0], None
        for i, (s, fill, room) in enumerate(zip((ask, say), spare[::2], spare[1::2])):
            first = goal - check.bits if s is side else 0
            for n in range(first, min(room, first if s is side else 8) + 1) if s in varying else ():
                s.rows, s.base = [r + fill * n for r in before[i][0]], before[i][1] + n
                one = next(sums_of(s, low, step, sizes=[goal], kinds=[check.kind]), None)
                if one:
                    over[i] = n
                    break
            if s in varying and not one:
                break
        found = one and attempt(one, varying)
        for s, was in zip((ask, say), before):
            if s:
                s.rows, s.base = was
        if found:
            found.over = tuple(over)
        return found

    varying = [s for s in (ask, say) if s and varied(s.rows)]
    if size is None or size > 0:
        sizes = range(16, 2, -1) if size is None else [size]
        got = crc_for(ask, say, step, ones, sizes)
        found = got and attempt(*got)
        if found and len(got[1]) == len(varying) and not folds(got[0].g) and (level == CRCS or not found.loose):
            return found                    # an xor of whole pieces looks like a crc as well
        some = [s for s in varying if turned.hopeful(s)] if level == TURNED else []
        if some and (not found or found.loose or folds(got[0].g) or len(got[1]) < len(varying)):
            first = got or (None, ())

            def fresh(got):
                """a factor of a check always fits too, so this one has to be another or to hold for more directions"""
                return got and (not first[0] or rest(first[0].g, got[0].g) or len(got[1]) > len(first[1]))

            got = turned.known(some, step)
            found = fresh(got) and attempt(*got)
            if found and len(got[1]) == len(varying) and not found.loose:
                return found
            if count:
                ask.lowest = count.at if low else count.at + count.bits
            got = turned.find(some, step, say, min(ones, EARLY), near=near, low=low)
            if fresh(got):
                crc, sides, cuts = got
                crc.swapped = True
                for side, (ends, word, more) in zip(sides, cuts):
                    side.must = {*ends, *range(ends[-1] if ends else 0, side.base + more - crc.bits + 1, word or WIDE * 99)}
                    side.may = {0} | side.must
                found = attempt(crc, sides, more)       # a last one of these is an answer if there are two
                if found:
                    return found
        for side in varying if level == SUMS else ():
            for got, _ in zip(islice(sums_of(side, low, step, sizes=sizes), MOST), left):
                found = usual(got, side)
                if found:
                    return found
                for more in range(min(ones, EARLY) + 1) if len(varying) == 2 else ():
                    found = attempt(got, varying, more)
                    if found:
                        return found
                found = later(got, side)
                if found:
                    return found
                found = attempt(got, [side])
                if found and len(varying) == 1:
                    return found
    if not tries or min(t.free for t in tries) > 0:
        attempt(None, [])
    if not tries:
        raise why
    found = min(tries, key=lambda t: t.free)
    found.apart = any(apart)
    return found


def forward(side, more):
    """an answer starts earlier, with bits which look like rest"""
    side.rows = ["1" * more + r for r in side.rows]
    side.base += more


def build(ask, say, span, low, step, odd, check, more, apart=False):
    look, reads, echo = answered(ask, say, low, step, span, apart) if say else ([], None, None)
    if any(x.two for x in look) and not apart:
        try:
            return built(ask, say, span, low, step, odd, check, more, look, reads, echo)
        except Unknown:
            return build(ask, say, span, low, step, odd, check, more, True)
    return built(ask, say, span, low, step, odd, check, more, look, reads, echo)


def built(ask, say, span, low, step, odd, check, more, look, reads, echo):
    weights, k = [None, None], 1
    sums = check if check and not isinstance(check, Crc) else None
    if sums:
        k, minus = sums.bits, None
        ends = [(x.at + p, x.to + p) for x in look for p in (0, x.bits)]
        for x in look:                  # nobody knows how many zeros stand at a low end of what is added
            if x.kind == "sum":
                low_end = (x.at, x.to) if low else (x.at + x.bits, x.to + x.bits)
                ends = [e for e in ends if e != low_end]
        stops = {p for p, _ in ends} | ({span.a, span.b} if span else set())
        if reads:
            stops |= {reads.at if low else reads.at + reads.size}
        for i, side in enumerate((ask, say)):
            if side and side.check:
                stop = stops if i == 0 else {p for _, p in ends}
                known = [(a, a + reads.bits) for a in range(reads.to, reads.to + reads.times * reads.bits, reads.bits)] if reads and i else ()
                one = next(sums_of(side, low, step, stop, known, [k], [sums.kind]), None)
                if not one:
                    raise Unknown("a check follows from no fields we can tell")
                if minus is None:
                    minus = sums.minus = one.minus
                if one.minus != minus:
                    raise Unknown("requests and answers have different checks")
                if side.may is None:
                    weights[i] = one.weights(low, side.head)
    plan = Plan(ask, say, low, step, span, look, reads, echo, weights, k)
    send, reply = plan.items()
    init = xor = 0
    if sums:
        sides = [(i, s) for i, s in ((send, ask), (reply, say)) if s and s.check]
        got = settle(sums, sides, low, step)
        if got is None:
            raise Unknown(APART)
        init, cuts = got
        fresh = [cut_anew(i, c, s, low) if c else i for (i, s), c in zip(sides, cuts)]
        if ask.check:
            send = fresh[0]
        if say and say.check:
            reply = fresh[-1]
    send, reply = grouped(send, reply)
    text = ""
    if check:
        text = line(check, init, low)
        send = send + ["check"] * bool(ask.check)
        reply = reply + ["check"] * bool(say and say.check)
    still = plan.q.still
    free = sum(not s for j, s in enumerate(still) if not (span and span.a <= j < span.b)) + (log2(len(set(ask.values))) if span else 0)
    free = free * len(ask.rows) + ask.each * sum(ask.values)
    same = twins(ask, span)
    free += 2 * len(ask.rows) * same
    new = 0
    if reads:                           # a word nobody heard before is as good as unexplained
        new = reads.bits * sum(reads.times + v * bool(say.each and not echo) for v in say.values) - reads.hits
    out = Found(send, reply, text, odd, low, more, free + new, bool(ask.check) + bool(say and say.check), same)
    out.heard, out.new = span.heard if span else (0, None), new
    if check:
        if isinstance(check, Crc) and ask.check and len(set(map(len, ask.rows))) == 1:
            out.crc = copy(check), len(ask.rows[0]) - check.bits
        have = [s for s in (ask, say) if s and s.check]
        out.proof = turned.proof(check, have) if not sums else k * (sum(len(set(s.rows)) for s in have) - 2 * len(check.cuts) - 1)
        out.lone = sums and have == [say] and sum(len({r[j - k] for r in say.rows}) > 1 for j in range(k)) == 1
    out.bare = not span and not ask.check and not same and 3 < sum(not s for s in still) <= len(ask.rows) - 8
    return out


def twins(ask, span):
    """columns which others tell, so a rule is missing"""
    seen, n, every = set(), 0, (1 << len(ask.rows)) - 1
    cols = columns(ask.rows, ask.head)
    free = [c for j, c in enumerate(cols) if c not in (0, every) and not (span and span.a <= j < span.b)]
    few = len(free) ** 2 << 4 > every               # so few frames make some columns alike by chance
    for c in () if few else free:
        n += c in seen
        seen |= {c, c ^ every}
    if span:
        n += any(c in seen for c in cols[span.a:span.b])
        if few and len(ask.rows) > 7:       # a bit next to a count which goes with one of its bits belongs to it
            near = [cols[j] for j in (span.a - 1, span.b) if 0 <= j < ask.head]
            n += any(x in (c, c ^ every) for x in near for c in cols[span.a:span.b] if c not in (0, every))
    if ask.each and len(ask.rows) > 9:
        for t in (0, -1):               # a word which never changes is none
            some = {ask.words(e)[t] for e, v in enumerate(ask.values) if v}
            n += len(some) == 1 and sum(map(bool, ask.values)) > 9
    if len(free) + 8 > len(ask.rows):
        return n
    basis = [every]                     # more frames than columns, so sums of others tell a rule as well
    for c in free:
        for x in basis:
            c = min(c, c ^ x)
        if c:
            basis.append(c)
    return max(n, len(free) + 1 - len(basis))


def line(check, init, low):
    if isinstance(check, Crc):
        k = check.bits
        text = f"crc {k} poly {check.g & (1 << k) - 1:#x}"
        text += f" init {check.init:#x}" if check.init else ""
        xor = check.xor
        text += f" xor {int(f'{xor:0{k}b}'[::-1], 2) if low != check.turned else xor:#x}" if xor else ""
        return text + (" refin" if low != check.swapped else "") + (" refout" if low != check.turned else "")
    end = " negate" if check.minus else ""
    if check.minus and init:            # one less with each bit turned is equal, and quicker on our chip
        init, end = init - 1, f" xor {(1 << check.bits) - 1:#x}"
    return f"{check.kind} {check.bits}" + (f" init {init:#x}" if init else "") + end


def answered(ask, say, low, step, span, apart=False):
    """how an answer follows from its request"""
    look, dark, _ = links(ask, say, low)
    solid = set(range(span.a, span.b)) if span else set()
    dark = added(ask, say, low, look, dark, solid, apart, step) if dark else []
    echo = None
    if say.each:
        echo = echoed(ask, say, low)
    if not dark and (echo or not say.each):
        return look, None, echo
    reads = recalled(ask, say, low, dark, say.each and not echo, step)
    place = range(reads.at, reads.at + reads.size)
    more = [i for x in look if x.kind == "xor" and x.at in place and x.at + x.bits - 1 in place for i in range(x.to, x.to + x.bits)]
    if more and dark:                   # few places, so a bit of a word goes with a bit of its place by chance
        ends = {min(dark) - 1, max(dark) + 1}
        while ends & set(more):
            dark = sorted({*dark, *(ends & set(more))})
            ends = {min(dark) - 1, max(dark) + 1}
        reads = recalled(ask, say, low, dark, say.each and not echo, step)
    end = reads.to + reads.times * reads.bits
    keep = []
    for x in look:                      # a copy inside words of memory is chance
        for a, b in ((x.to, min(x.to + x.bits, reads.to)), (max(x.to, end), x.to + x.bits)):
            if a < b:
                keep.append(type(x)(a, x.at + a - x.to, b - a, x.kind, x.add[a - x.to:b - x.to] if x.kind == "xor" else x.add))
    if any(not reads.to <= i < end for i in dark):
        raise Unknown(ORPHAN)
    return keep, reads, echo


def echoed(ask, say, low):
    """repeated words of a request come back, returns xor or sum and a number"""
    w = say.each
    if ask.each != w:
        return None
    pairs = [(number(x, low), number(y, low)) for e in range(len(ask.rows)) for x, y in zip(ask.words(e), say.words(e))]
    mask = (1 << w) - 1
    if len({x ^ y for x, y in pairs}) == 1:
        return "xor", pairs[0][0] ^ pairs[0][1]
    if len({y - x & mask for x, y in pairs}) == 1 and w <= 16:
        return "sum", pairs[0][1] - pairs[0][0] & mask
    return None
