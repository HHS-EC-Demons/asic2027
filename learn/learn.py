#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""writes a description of a protocol from a recording of two sides which talk

usage learn.py heard.txt
prints lines of docs/describe.md, or a line which starts with # and tells what stays open
"""

import os
import re
import sys
from bisect import bisect_right
from collections import Counter
from copy import copy
from itertools import zip_longest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
from clocked import Clocked, splits     # noqa: E402
import bits as wire                     # noqa: E402
import levels                           # noqa: E402
from cut import Item                    # noqa: E402
from ends import FLIP, Loose, lengths   # noqa: E402
from frame import ALL, ALWAYS, CRCS, SUMS, TURNED, WIDE, explain, one_answer # noqa: E402
from ours import ROLES, answers, inside, limits, rests      # noqa: E402
from rule import Unknown, columns, counted, number      # noqa: E402
from sheet import Mistake, Sheet        # noqa: E402
from tape import whole, windows         # noqa: E402
from timed import Timed, characters, halves, pulses     # noqa: E402
import rule                             # noqa: E402
import turned                           # noqa: E402
from turns import Numbers, again, chains, framed, shares        # noqa: E402
from wires import Roles                 # noqa: E402


MOST = 7                                # bits our chip counts in front of a stuffed one
ENOUGH = 400                            # exchanges which tell all rules
CHANCE = 45                             # no check fits so many bits by chance


def with_clock(roles):
    talk = Clocked(roles)
    best, unsure, why, tries = {}, {}, None, []     # one with an answer and one without, and such without a check for longer requests
    room = whole(roles.windows)
    room = room and room / 2.5          # two edges of a clock, and data moves at every other bit
    for low in (False, True):
        try:
            tries += [(low, *x) for x in splits(talk, low)]
        except Unknown as e:
            why = why or e
    sure = {id(t): talk.driven(t[1], t[3]) if t[2] and talk.late else 0 for t in tries}
    most = max(sure.values(), default=0)
    if most > 20:                       # another side moves this wire for sure, and nearly tells from where on
        tries = [t for t in tries if sure[id(t)] > most - 15]
    longer = []                         # last bits of a request may look like a line which waits
    for low, asks, says, after, ones in tries:
        for n in range(1, min(ones, 16) + 1):
            longer.append((low, [q + (q[-1] if len(roles.data) == 2 else "1") * n for q in asks], says, after - n, ones - n))
    for level, some, words in ((CRCS, tries, ALWAYS), (SUMS, tries, ALWAYS), (SUMS, longer, (None,)), (SUMS, longer, (0, 1)),
                               (TURNED, tries, ALWAYS), (TURNED, longer, ALWAYS)):      # a crc is quick to find, a parity takes long
        for one in some:
            low, asks, says, after, ones = one
            if (level == TURNED or some is longer) and len(asks) < 12:
                continue
            if level == TURNED and some is longer and len(set(asks)) > 16:      # last bits of a crc would move
                break
            try:
                found = explain(asks, says, low, 1, ones, words, level, room, budget=ALL // 4 if some is longer else ALL)
            except Unknown as e:
                why = why or e
                continue
            keep = unsure if some is longer and not (found.sure or "check" in found.send and found.proof > CHANCE) else best
            rank, late = (*found.rank, 0), sure.get(id(one), 0)
            if says:                    # a rest tells two frames, but a last word of a check may look like one
                lone = len(set(asks)) == 1 or "check" in found.send and "check" not in found.reply
                rank = *found.rank, -999 if says == asks else (3.1 if lone else 1) - 0.7 * after - late + 9 * found.odd_sum
            good = bool(says)
            if good not in keep or rank < keep[good][0]:
                quiet = after + min(len(r) - len(r.lstrip("1")) for r in says) if says else 0
                keep[good] = rank, found, after - found.moved, late, quiet, says and min(len(r.lstrip("1")) for r in says), {q[-1] for q in asks}
            if some is longer and keep is best and not found.half:      # no other length has a check too
                break
        if best:
            two = True in best and (False not in best or likelier(*best[True], *best[False]))
            one = best[two]
            weak = one[1].weak or level == CRCS and one[1].turns        # a sum may explain more
            weak |= some is tries and one[1].half       # last bits of a sum may look like a line which waits
            if not weak and (one[1].sure or one[1].proven or one[1].done and not (two and one[3] + 0.7 * max(one[4] - 3, 0) < -2)):
                break
    if not best:
        one = unsure.get(True) or unsure.get(False)
        if not one:
            raise why or Unknown("no request and answer fit")
    _, found, after, *_, ends = one
    ask = next(d for d in roles.data if len(roles.data) == 1 or d != talk.back)
    out = [names(roles, ask), f"code    clock {'first' if talk.early else 'second'}",
           f"rest    {'high' if talk.rest else 'low'}", *talk.numbers(after)]

    def tries():
        for one in found.forms(1):
            lines = [x.format(after=after) for x in one.lines()]
            for more, early in still(one, after, len(roles.data) == 2, ends):
                yield fitted(lambda high: written(out + held(one.lines(), more, early, after, max(ends) if len(roles.data) == 2 else "1"), high), found.heard)
            yield fitted(lambda high: written(out + lines, high), found.heard)
    return first_taken(tries(), highest("\n".join(found.lines())))[0]


def still(one, after, two, ends):
    """how many bits of a wait may be last ones of a request and first ones of an answer, as a wire which holds or rests looks alike

    a wire for both directions rests for a bit at least"""
    if not one.reply:
        return
    fixed = [x != "check" and x.value is not None for x in (one.send[-1], one.reply[0])]
    free = "check" not in one.reply
    if one.odd is not None:             # a field with two more ones has this same parity, and one more field needs a parity like its bits
        early = max(0, min(after - (not two), 4, WIDE - one.reply[0].bits)) // 2 * 2 if free and fixed[1] else 0
        level = int(max(ends))
        more = next((n + 1 for n in (3, 2, 1) if (n * level + one.odd) % 2 == level), 0) if two and len(ends) == 1 else 0
        more = more if more <= after else 0
        yield from (w for w in ((more, min(early, (after - more) // 2 * 2)), (0, early)) if any(w))
        return
    if two:
        room = after
        more = min(after, 4) * (len(ends) == 1)
    else:
        room, tail = after - 1, "check" not in one.send
        more = min(room if fixed[0] and not fixed[1] else room // 2 if fixed[1] and not fixed[0] else (room + 1) // 2, 4) * tail
    most = WIDE if all(x != "check" and x.value is not None for x in one.reply) else 4      # a check of an answer which never changes may be full of ones
    yield from (w for w in dict.fromkeys((more, min(room - more, n) * free) for n in (most, 4, 0)) if any(w))


def held(lines, more, early, after, level):
    """a request with its last level `more` bits longer and an answer with ones `early` bits before, as some of these may belong to a frame"""
    out, odd = [], any(x.startswith("parity") for x in lines)
    for x in lines:
        x = x.format(after=after - more - early)
        if x.startswith("send") and more:
            x += f" fix0:{more - odd}={int(level) * ((1 << more - odd) - 1)}"
        if x.startswith("reply") and early and odd:
            low = "order   low" in lines
            x = re.sub(r"(fix\d+):(\d+)=(\d+)", lambda m: wider(m[1], int(m[2]), int(m[3]), early, low), x, count=1)
        elif x.startswith("reply") and early:
            x = re.sub(r"after \d+", rf"\g<0> ones:{early}={(1 << early) - 1}", x)
        out.append(x)
    return out


def wider(name, bits, value, ones, low):
    """a constant field with ones in front"""
    more = (1 << ones) - 1
    return f"{name}:{bits + ones}={value << ones | more if low else value | more << bits}"


def likelier(rank, found, _, late, quiet, behind, _ends, other, alone, *_more):
    """is a line with an answer likelier than one without, where bits nobody explains and times of a shared wire count alike

    many ones in a row are a rest and no constant, `quiet` tells how many, unless a check explains these with bits `behind`"""
    told = "check" in alone.send and behind < int(alone.check.split()[1])
    bits = alone.free - found.free + 1.44 * late + max(quiet - 3, 0) * (not told)
    return bits > 0 if abs(bits) > 3 else rank[:2] < other[:2] if told else rank < other


def fitted(write, heard, times=None):
    """a description which our compiler takes for both roles, or else for one, and what it cannot do"""
    limit, first = "", times and dict(vars(times))
    for roles in (ROLES, *((role,) for role in ROLES)):
        if times:
            vars(times).update(first)
        text, stop = suited(write, heard, times, roles)
        limit = limit or stop
        if not stop:
            return text, limit
    return write(None), limit


def suited(write, heard, times, roles):
    """a description which our compiler takes, with fewer words, a later answer or a better clock if it has to be, and what it cannot do

    `write` gives lines for a highest count, `heard` is a lowest and a highest one"""
    count = re.search(r"count:\d+=(\d+)\.\.(\d+)", write(None))
    top = least = None

    def said():
        return write(top) if least is None else re.sub(r"(count:\d+=)\d+", rf"\g<1>{least}", write(top))

    def why():
        text = said()
        stop = next((x for role, x in limits(text).items() if role in roles), "")
        if not stop and times and times.late and "device" in roles and answers(text) > times.last:
            stop = "a device answers too late"
        return stop

    def tuned():
        """goes back to what was heard step by step, until our compiler takes these times, returns what it still cannot do"""
        while True:
            stop = why()
            if not stop or not times or stop.startswith("too long"):
                return stop
            if re.search(r"is \d{3,} clocks behind", stop):     # only a better clock may help so much
                if times.error == times.least:
                    return stop
                times.error = times.least
                continue
            if "answers too late" in stop:
                times.late -= 1
            elif "an answer may come" in stop and times.error > times.least:
                times.error = times.least
            elif "an answer may come" in stop and times.soon < times.first:
                times.soon += 1
            elif times.error > times.least:
                times.error = max(times.least, times.error - 0.2)
            elif times.late and times.late > times.last:
                times.late -= 1
            else:
                return stop

    def fair():
        text = said()
        return times.fair(rests(text, "controller") or times.gap, rests(text) or 0)

    first, best = times and dict(vars(times)), None
    for least in (None, heard[0]) if count and int(count[1]) < heard[0] else (None,):     # our compiler may take more words if a frame without any never comes
        if times:
            vars(times).update(first)
        top = None
        stop = tuned()
        if stop and count:
            low, high = heard[1], int(count[2])
            top = low
            stop = tuned()
            while not stop and high - low > max(1, low // 8):   # long frames take our compiler long
                top, before = (low + high) // 2, times and dict(vars(times))
                if tuned():
                    high = top
                    if times:
                        vars(times).update(before)
                else:
                    low = top
            top = low
        while not stop and times and len(roles) == 2 and times.gap - 1 > inside(said()):      # a shorter gap as long as this suits both better
            now = fair()
            times.gap -= 1
            if now > 0.9999 or why() or fair() <= now or times.late and answers(said()) > times.safe:
                times.gap += 1
                break
        rank = bool(stop), -highest(said())
        if best is None or rank < best[0]:
            best = rank, said(), stop, times and dict(vars(times))
        if not stop and top is None:
            break
    if times:
        vars(times).update(best[3])
    return best[1:3]


def first_taken(tries, wish=0):
    """a first text which our compiler takes, up to a highest count of `wish` if one goes so far, and what it cannot do"""
    best = None
    for text, stop in tries:
        rank = bool(stop), wish - highest(text)
        if best is None or rank < best[0]:
            best = rank, (text, stop)
        if not stop and highest(text) >= wish:
            break
    return best and best[1]


def highest(text):
    """last value of a count, 0 if there is none"""
    count = re.search(r"count:\d+=\d+\.\.(\d+)", text)
    return int(count[1]) if count else 0


def ranged(text, low, high, keep=False):
    """text with another range of a count, or with one which holds its old one too"""
    def new(m):
        a, b = (min(low, int(m[3])), max(high, int(m[4]))) if keep else (low, min(high, (1 << int(m[2])) - 1))
        less = re.search(r"\*count-(\d+)", text)
        return f"{m[1]}{max(a, int(less[1]) if less else 0)}..{b}"
    return re.sub(r"(count:(\d+)=)(\d+)\.\.(\d+)", new, text)


def written(lines, high):
    """text of a description, with another highest count if one is given"""
    text = "\n".join(lines) + "\n"
    return text if high is None else re.sub(r"(count:\d+=\d+\.\.)\d+", lambda m: m[1] + str(high), text)


def names(roles, ask):
    out = ["data"] * roles.count
    if roles.clock is not None:
        out[roles.clock] = "clock"
    if roles.select is not None:
        out[roles.select] = "select"
    if len(roles.data) == 2:
        out[roles.data[ask == roles.data[0]]] = "back"
    return "wires   " + " ".join(out)


def readings(talk):
    """codes which suit all times, a text for each and one for its opposite, and frames"""
    got = [g for way in (pulses, halves) for g in way(talk) if sum(len(f.bits) for f in g[2]) > 5 * len(g[2])]
    got = got or list(characters(talk))
    most = max((moves(frames) for *_, frames in got), default=0)
    return [g for g in got if moves(g[2]) > 0.8 * most]


def moves(frames):
    """level changes which some frames explain"""
    return sum(f.changes for f in frames if f)


class Try:
    """one way to read all frames, `read` turns one into bits behind a lead"""

    def __init__(self, code, step, frames, pairs, lead, read, fill="0", stuff=None, order=0):
        self.code, self.step, self.frames, self.lead = code, step, frames, lead
        self.order = order              # likely ways have a small one
        self.read, self.fill = read, fill
        self.pairs = pairs = [(q, a) for q, a in pairs if read(q) and (a is None or read(a))]
        self.stuff = stuff              # how many bits, of both kinds, and which count
        self.asks, self.says = [[read(f) for f in s] for s in sides(pairs[:ENOUGH])]    # frames as `Loose`

    def rows(self, low):
        for got, keep in lengths(self.asks, self.says, low, self.fill) if self.asks else ():
            pairs = [self.pairs[i] for i in keep]
            if self.says and not any(got[1]) and self.spare(got, pairs)[3]:     # an answer has one bit at least
                got[1][:] = [self.fill] * len(keep)
            yield got[0], got[1] if self.says else None, pairs

    def spare(self, rows, pairs):
        """a bit which looks like rest, and how many of these may follow all frames, for requests and for answers"""
        out = []
        for side, some in zip(rows, sides(pairs)):
            out += [self.fill, min((self.read(f).spare(len(r)) for r, f in zip(side, some)), default=0)]
        return out

    def before(self, n, never=False):
        """data bits which come in front if a lead ends n bits earlier, None if this reads all others in another way, or if it may read `never` heard ones so"""
        if n >= len(self.lead):
            return None
        bits = self.lead[len(self.lead) - n:]
        if not self.stuff:
            return bits
        most, same, zero = self.stuff
        turn = FLIP if zero == "1" else {}
        got = levels.taken(bits.translate(turn), 0, most, same)
        if not got:
            return None
        bits, run, last = got
        if same or last == "0":
            last = last.translate(turn)
            if never or run + max(len(f.text) - len(f.text.lstrip(last)) for f in self.asks + self.says) >= most:
                return None
        return bits.translate(turn)

    def units(self, frame, bits, lead):
        """how long a frame is, now all its bits are known"""
        if self.code[0].startswith(("manchester", "biphase")):
            return 2 * (lead + len(bits))
        if self.code[0].startswith(("plain", "flip")):
            return lead + (levels.length(bits, *self.stuff) if self.stuff else len(bits))
        return frame.units


def sides(pairs):
    return [q for q, _ in pairs], [a for _, a in pairs if a]


def told(way, pairs):
    """level changes which a reading explains, some frames are a request and its answer with no clear pause"""
    asks, says = sides(pairs)
    known = {id(f): f for f in asks + says}
    if not says:
        return moves(known.values())
    longest = max(a.start - q.end for q, a in pairs)
    qs, cs = [f.units for f in asks], [f.units for f in says]
    few, most = min(qs) + min(cs), max(qs) + max(cs) + 16
    glued = max(qs) - min(qs) < 9 > max(cs) - min(cs)
    ends = {f.bits for f in says}       # answers which hardly change tell where a pause was
    ends = tuple(ends) if len(ends) < 5 and min(map(len, ends)) > 5 else ()
    windows, more = {}, []
    for f in sorted(way.frames, key=lambda f: f.start):
        windows.setdefault(id(f.window), []).append(f)
        if glued and few <= f.units <= most or ends and f.units > few and f.bits.endswith(ends):
            more.append(f)
    for some in windows.values():       # a first or last frame of a window may lack its other half
        lone = [f for f in (some[0], some[-1]) if id(f) not in known]
        if len(some) != 2 or len(lone) < 2 or some[1].start - some[0].end > longest:
            more += lone
    return moves({**known, **{id(f): f for f in more}}.values())


def headed(pairs, rows):
    """keeps exchanges which start like most others do, `rows` holds bits of each frame, returns these bits too"""
    head = levels.common(rows)
    rows, keep = iter(rows), []
    for pair in pairs:
        if all([next(rows).startswith(head) for f in pair if f]):
            keep.append(pair)
    return keep, head


def by_time(roles, talk):
    """readings of codes with a level for each half, mark, space or character"""
    for text, opposite, frames in readings(talk):
        kind = text[0].split()[0]
        step = int(text[0].split()[1]) if kind == "uart" else 1
        for nth, pairs in enumerate(shares(roles, frames)):
            sizes = [0]
            if kind in ("manchester", "biphase"):
                pairs, head = headed(pairs, [f.bits for p in pairs for f in p if f])
                if not pairs or not head:       # these codes need a lead
                    continue
                short = min(len(f.bits) for p in pairs for f in p if f)
                most = max(min(len(head), 64, short - 4), 1)
                sizes = [most, *range(most + 1, min(len(head), short - 1) + 1)]     # few bits of a short answer may be left
            for n, size in enumerate(sizes):
                lead = pairs[0][0].bits[:size] if pairs else ""
                for code, turned in ((text, False), (opposite, True))[:1 + bool(opposite)]:
                    def read(f, turned=turned, lead=lead):
                        out = Loose([(f.bits[len(lead):], f.more)]) if f.bits.startswith(lead) else None
                        return out.turned() if out and turned else out
                    yield Try(code, step, frames, pairs, lead.translate(FLIP) if turned else lead, read, "1" if turned else "0",
                              order=nth + turned / 2 + n / 8)


def by_level(roles, talk):
    """readings of codes plain and flip"""
    for nth, frames in enumerate(levels.cuts(talk)):
        try:
            every = shares(roles, frames)
        except Unknown:                     # too few of these
            continue
        for n, pairs in enumerate(every):
            yield from by_stuffing(talk, frames, pairs, 2 * nth + n)


def by_stuffing(talk, frames, every, order):
    for same in (True, False):
        def bits(f, n=0, same=same):
            """bits of a frame, at least n of these"""
            return levels.filled(f.bits, n) if same else levels.flips(levels.filled(f.bits, n))
        pairs, head = headed(every, [bits(f, 64) for p in every for f in p if f])
        rows = [bits(f) for p in pairs for f in p if f]
        for nth, (start, most) in enumerate(levels.stuffings(head, rows, same)):
            if sum(levels.loose(b, start, most, same) is None for b in rows if len(b) > start) > len(rows) // 25:
                continue
            for turned in (talk.rest == 1,) if same else (False, True):
                def read(f, turned=turned, lead=head[:start], most=most, same=same):
                    row = bits(f, len(lead), same)
                    out = levels.loose(row, len(lead), most, same) if row.startswith(lead) else None
                    return out.turned() if out and turned else out
                kind = "equal" if same else "ones" if turned else "zeros"
                code = ["plain" if same else f"flip {0 if turned else 1}"] + ([f"stuff   {most} {kind}"] if most else [])
                lead = head[:start].translate(FLIP) if turned else head[:start]
                yield Try(code, 1, frames, pairs, lead, read, "1" if turned else "0", (most, same, "1" if turned else "0") if most else None,
                          order + nth + (turned and not same) / 2 + 20 * (most > MOST))


def news(asks, says):
    """how many bits of an exchange are new, sums of others tell all else if enough frames were heard"""
    both, more = [asks] + ([says] if says else []), 0
    least = [min(map(len, rows)) for rows in both]
    for rows, n in zip(both, least):
        if rows is asks or not returned(asks, rows, n):
            more += sum(map(len, rows)) / len(rows) - n
    new = rank(both, least) + more
    if more:                            # a crc suits frames with zeros behind as well
        new = min(new, rank(both, [max(map(len, rows)) for rows in both]))
    return new


def rank(both, sizes):
    """how many first bits of requests and answers follow from no others, a copy never counts if so many frames have no equal bits by chance"""
    every, free = (1 << len(both[0])) - 1, []
    for rows, n in zip(both, sizes):
        free += [c for c in columns([r.ljust(n, "0") for r in rows], n) if c not in (0, every)]
    basis = [every]
    for c in free:
        for x in basis:
            c = min(c, c ^ x)
        if c:
            basis.append(c)
    new = len(basis) - 1
    unsure = min(max(new + 8 - len(both[0]), 0) / 7, 1)     # as many as frames, so there may be more
    many = len({min(c, c ^ every) for c in free} if len(free) ** 2 < every else free)
    return new + unsure * (many - new)


def returned(asks, says, n):
    """do words of a request come back in an answer behind its first n bits, as some bits then differ in one way at each place"""
    most = max(map(len, says))
    if most == n:
        return False
    long = max(map(len, asks))
    qs, cs = columns([r.ljust(long, "0") for r in asks], long), columns([r.ljust(most, "0") for r in says], most)
    here = {}
    for i in range(n, most):            # exchanges with a bit at this place, if there are some and not all of these are alike
        some = sum((len(a) > i) << e for e, a in enumerate(says))
        if some.bit_count() > 11 and cs[i] & some not in (0, some):
            here[i] = some
    for shift in range(-24, 41):
        same = 0
        for i, some in here.items():
            if 0 <= i + shift < long:
                same += (cs[i] ^ qs[i + shift]) & some in (0, some)
        if same > 2:
            return True
    return False


def alike(asks, says):
    """do answers look like more requests, with as many bits which never change and none which follow a request, or even all alike"""
    if not says or any(abs(f(map(len, asks)) - f(map(len, says))) > 1 for f in (min, max)):
        return False
    if len({*asks, *says}) == 1:
        return 3
    n, every = min(map(len, asks + says)), (1 << len(asks)) - 1
    qs, cs = columns(asks, n), columns(says, n)
    moves = [c not in (0, every) for c in qs]
    if moves != [c not in (0, every) for c in cs] or any(q != c for q, c, m in zip(qs, cs, moves) if not m):
        return False
    known = {x for c in qs for x in (c, c ^ every)} - {0, every}
    return known.isdisjoint(cs)


def near(a, b, places):
    """are these bits of two frames far more alike than chance allows"""
    n = len(places)
    return sum(a[i] != b[i] for i in places) < n / 2 - 1.5 * n ** 0.5


def echoes(rows):
    """do frames often repeat much of what one before said, as answers do and requests hardly"""
    every, n = (1 << len(rows)) - 1, min(map(len, rows))
    moves = [i for i, c in enumerate(columns(rows, n)) if c not in (0, every)]
    return len(moves) > 23 and sum(near(a, b, moves) for a, b in zip(rows, rows[1:])) > len(rows) / 4


def twice(one, other, level):
    """is another way worth a try after one with a check for all which moves, both hold a way, an order of bits and bits of an exchange

    a first one has no such bits if all of these were seen, and tells if only its requests have a sum"""
    (a, low, long, half), (b, turned, bits) = one, other
    if bits < long and len(a.pairs) == len(b.pairs):        # what always looks like rest may be none of its bits
        return True
    if half and low == turned and a.code != b.code:         # with each bit inverted a sum of answers starts with another number
        return True
    if a is b:
        return level == SUMS and low != turned          # half of a sum may suit an order which is wrong
    return a.stuff and a.code == b.code and low == turned and len(a.lead) != len(b.lead)    # a stuffed bit looks like data behind a wrong lead


def rare(way):
    """does it need more equal bits for a stuffed one than most codes do, as other frames may look like this"""
    return bool(way.stuff) and way.stuff[0] > MOST


def lonely(found):
    """constant fields of two bits behind others, which few frames have, but zeros next to a count are part of this, and a single bit is a parity in most of these"""
    n = 0
    for side in (found.send, found.reply):
        side = [x for x in side or () if x != "check"]
        for a, x, b in zip(side, side[1:], side[2:] + [None]):
            if x.value is not None and x.bits < 3 and a.value is None and a.name != "count" and (b is None or b.value is None and b.name != "count"):
                n += 5 - 2 * x.bits
    return n


def strange(found):
    """does its check start or end with a number of no common use, as with each bit inverted most do"""
    def common(check):
        _, k, *more = check.split()
        return all(int(v, 16) in (0, (1 << int(k)) - 1) for name, v in zip(more, more[1:]) if name in ("init", "xor"))
    return bool(found.check) and not any(map(common, found.alike))


def ranked(roles, ways):
    """all ways with what each of them explains, best first, and a reason if there is none"""
    got, why = [], None
    tries = [(way, low, *rows, told(way, rows[2] + way.pairs[ENOUGH:]), way.order + n / 4)
             for way in ways for low in (False, True) for n, rows in enumerate(way.rows(low))]
    most = max((t[-2] for t in tries), default=0)
    if tries:
        tries = [t for t in tries if one_answer(*t[2:4])]
        why = None if tries else Unknown("one request gets more than one answer")
    if any(t[3] for t in tries):
        tries = [t for t in tries if t[3] or not echoes(t[2])]
    tries = [((news(*t[2:4]) + 200 * (1 - t[-2] / most)) / (1 + bool(t[3])) + 3 * alike(*t[2:4]), t[-1], *t[:-1]) for t in tries]
    tries.sort(key=lambda t: (round(3 * t[0]), t[1]))   # a right reading needs few bits, since checks and parity follow from others
    least = min((t[0] for t in tries), default=0)
    tries = [t for t in tries if t[0] < 1.15 * least + 5]
    two = any(t[5] for t in tries)
    slow = Counter()                    # a last level takes long, so only likely ways of each code get there
    for level, bits in ((CRCS, 1 << 20), (SUMS, 1 << 19), (TURNED, 1 << 19)):    # a crc is quick to find
        good, firsts, before, failed = {}, [], [], set()    # codes with a check for all which moves, news of these, and all with a result or none
        if level == SUMS:               # a parity suits one of two ways only, as each bit of another is inverted
            odd = {id(g[4]) for g in got if g[3].odd is not None}
            tries.sort(key=lambda t: id(t[2]) not in odd)
        if level == TURNED:             # what explained most so far comes first, and in turns with these what nothing fits yet
            seen = {}
            for g in sorted(got, key=lambda g: g[0][1]):
                seen.setdefault(id(g[5]), len(seen))
            tries.sort(key=lambda t: rare(t[2]))
            some = sorted((t for t in tries if id(t[4]) in seen), key=lambda t: (rare(t[2]), seen[id(t[4])]))
            tries = [t for both in zip_longest(some, [t for t in tries if id(t[4]) not in seen]) for t in both if t]
        for few, _, way, low, asks, says, pairs, moved in tries:
            bits -= sum(map(len, asks + (says or [])))
            if bits < 0:                # all of these took long enough
                break
            lost, kind = 1 - moved / most, way.code[0].split()[0]
            late = few > least + (0.6 if few * (1 + bool(says)) + 8 < len(asks) else 2.1)     # sums tell news only if many frames were heard
            long = len(asks[0]) + len(says[0]) if says else len(asks[0])
            if not twice(good[kind], (way, low, long), level) if kind in good else good and few > min(firsts) + 1:
                continue
            same, frames = (way.code[0], way.lead, way.stuff, low), frozenset(zip(asks, says or asks))
            if (same, frames) in failed:
                continue
            if level == TURNED:
                one = kind, bool(says)
                if len(asks) < 12 or lost > 0.5 or slow[one] == (16 if says else 10) or slow[id(way), low] == 4:
                    continue
                slow[one] += 1
                slow[id(way), low] += 1
            if any(k == same and frames <= f for k, f in before):       # fewer frames tell no more
                continue
            room = whole(roles.windows)
            if room:
                room *= sum(map(len, asks + (says or []))) / (moved + 2 * len(asks) * (roles.select is not None))
            try:
                found = explain(asks, says, low, way.step, 0, (None,) if way.code[0].startswith("uart") else ALWAYS, level, room, way.before,
                                way.spare((asks, says or []), pairs))
            except Unknown as e:
                why = why or e
                failed.add((same, frames))
                continue
            before.append((same, frames))
            proven = found.sure and found.proof > CHANCE
            if proven and few < least + 5 and (says or not two):
                late = False
            unseen = [[len(r) - way.read(f).least for r, f in zip(rows, some)] for rows, some in zip((asks, says or []), sides(pairs))]
            still = round(2 * sum(silent(f) for p in pairs for f in p if f) / len(pairs))
            rank = (not proven or lost > 0.1, (found.free / len(asks) + 200 * lost) / (1 + bool(says)) + 9 * (bool(says) and len({*asks, *says}) == 1),
                    found.rank[1], bool(says), found.price + 2 * lonely(found) + strange(found), rare(way), sum(map(sum, unseen)), still)
            got.append((rank, late, len(got), found, way, asks, says, pairs, few))
            if found.sure and not late and found.price < 8 and not strange(found):     # with each bit inverted words may look better
                good.setdefault(kind, (way, low, long * any(min(x, default=0) for x in unseen), found.half))
                firsts.append(few)
        if got:
            _, late, _, found, _, _, says, _, new = min(got)
            if not late and not found.weak and (found.sure or found.done and new < least + 0.1 and (says or not two)):
                break
    return sorted(got), why


def without_clock(roles):
    talk, why, best, least, part = Timed(roles), None, None, None, 0
    every = sum(w.changes(d, w.start, w.end + 1) for w in roles.windows for d in roles.data)
    for ways in (by_time, by_level):    # times of a code tell more than levels, which any line has
        got, reason = ranked(roles, ways(roles, talk))
        why, before = why or reason, part
        part = got and told(got[0][4], got[0][7]) / every
        if best and not (got and (got[0][0] < least or part > before + 0.1)):
            break

        def tries():
            nonlocal why
            tried = Counter()           # frames cut at a wrong place read in many ways, and none of these suits all
            for x in got:
                tried[id(x[4].frames)] += 1
                if tried[id(x[4].frames)] > 6:
                    continue
                try:
                    yield checked(roles, talk, *x[3:8])
                except (Unknown, Mistake, wire.Wrong) as e:     # a next one may suit all frames
                    why = why or e
        best = first_taken(tries()) or best
        if best and not (got and by_chance(part, *got[0])):
            break
        least = got and got[0][0]
    if best:
        return best[0]
    raise why if isinstance(why, Unknown) else Unknown(f"no code fits, {why}" if why else "no code fits")


def by_chance(part, rank, _late, _nth, found, way, asks, says, _pairs, few):
    """do characters leave more bits unexplained than are new, or many level changes, as a short frame of another code looks like one character

    frames which are all alike may be anything, and one which ends too late would keep a shared wire"""
    same = says and len(set(asks)) == len(set(says)) == 1
    return way.code[0].startswith("uart") and not found.sure and (part < 0.9 or len(asks) > 15 and rank[1] > few + 1 or same)


def silent(f):
    """units a frame is at rest before its first edge and behind its last one"""
    edges = f.window.wires[f.wire]
    i, j = (bisect_right(edges, (t, 2)) for t in (f.start - 0.4 * f.unit, f.end + 0.4 * f.unit))
    return (edges[i][0] - f.start + f.end - edges[j - 1][0]) / f.unit


def ended(found, answer, longer, parsed):
    """puts a check of all requests behind an answer which never changes if its last bits looked like rest, returns this answer too

    `longer` gives an answer with so many bits, `parsed` reads a description, and a check fits by chance now and then, so only a few get a try"""
    if "check" not in found.send or "check" in found.reply or any(i.value is None for i in found.reply):
        return found, answer
    k, odd = int(found.check.split()[1]), found.odd is not None
    left = 1 << k >> 2
    plain = "crc" in found.check and ("refin" in found.check) == found.low and not odd      # nobody has to know where fields end
    for cuts in (1,) if plain else (1, 2):
        for more in range(k):
            row = longer(len(answer) + more) if more else answer
            end = len(row or "") - k - odd
            for cut in (0,) if cuts == 1 else range(end - 1 - odd, odd, -1):
                ends = [cut, end] if cut else [*range(end % 16 or 16, end, 16), end] if plain else [end]
                fields = [(a, b) for a, b in zip([0, *ends], ends) if b]    # a lead may hold all in front of a check
                if any(not odd < b - a <= WIDE or odd and row[a:b].count("1") % 2 != found.odd for a, b in fields):
                    continue
                for check in dict.fromkeys(found.alike):
                    if left <= 0:
                        return found, answer
                    left -= more > 0
                    one = copy(found)
                    one.check = check
                    one.reply = [Item(f"end{n}", b - a - odd, value=number(row[a:b - odd], found.low)) for n, (a, b) in enumerate(fields)] + ["check"]
                    sheet = parsed(one)
                    if wire.encode(sheet, sheet.reply, {f.name: [f.value] for f in sheet.reply}) == row:
                        return (one, row) if more else (found, answer)
    return found, answer


def checked(roles, talk, found, way, asks, says, pairs):
    """all lines, numbers of times come from each frame which suits all others"""
    more = way.before(found.back) if found.back else ""
    lead = way.lead[:len(way.lead) - found.back]
    wire_names = names(roles, pairs[0][0].wire)

    def told_by(one, finer=1):
        """lines without numbers of times, pulses may count in finer units"""
        code = way.code if finer == 1 else [re.sub(r"\d+", lambda m: str(int(m[0]) * finer), x) for x in way.code]
        return [wire_names, f"code    {code[0]}", f"rest    {'high' if talk.rest else 'low'}", *code[1:],
                *[f"lead    {lead}"] * bool(lead), *one.lines()]

    def parsed(one):
        timing = ["select  low 0 0"] * (roles.select is not None) + ["rate 1000", "gap 1"]
        return Sheet(ranged("\n".join(told_by(one) + timing).format(after="0..1000"), 0, 255))

    def longer(n):
        got = {way.read(a).of(n - len(more), way.fill) for _, a in pairs}
        return more + got.pop() if len(got) == 1 and None not in got else None

    asks, says = [says and [more + r + way.fill * over for r in says] for says, over in zip((asks, says), found.over)]
    if says and way.step == 1 and len(set(says)) == 1:
        found, answer = ended(found, says[0], longer, parsed)
        says = [answer] * len(says)
    sheet = parsed(found)
    if sheet.code == "uart":
        sheet.parity = None                     # our reader took these bits away
    count, memory = counted(asks, says or [""] * len(asks), found.low), {}

    def row(f, side, count_of):
        """data bits of a frame"""
        got = way.read(f)
        if not got:
            return None
        if count:
            n = count.base[side] + count.each[side] * count_of(more + got.text + way.fill * 16)
        else:
            n = len((asks, says)[side][0])
        known = got.of(n - len(more), way.fill)
        if known is None:
            return None
        f.units = way.units(f, more + known, len(lead))
        return more + known

    def ask(f):
        text = row(f, 0, lambda b: number(b[count.at:count.at + count.bits], found.low))
        try:
            heard[id(f)] = text and wire.decode(sheet, sheet.send, text)
        except wire.Wrong:
            return None
        return heard[id(f)]

    def say(f, v):
        text = row(f, 1, lambda b: v[sheet_count(sheet)][0] + shift)
        try:
            if not text:
                return False
            trial = dict(memory)
            wire.follows(sheet, v, wire.decode(sheet, sheet.reply, text, v), trial)
        except wire.Wrong:
            return False
        memory.update(trial)
        return True

    shift, heard = 0, {}
    if count:
        v = wire.decode(sheet, sheet.send, asks[0])
        shift = number(asks[0][count.at:count.at + count.bits], found.low) - v[sheet_count(sheet)][0]
    rows = [g for g, _, _ in framed(roles, way.frames)] if roles.select is not None else chains(way.frames)
    pairs, odd = again(rows, bool(says), ask, say, {id(f): k for p in pairs for k, f in enumerate(p) if f})
    if len(pairs) < 4 or moves(f for p in pairs for f in p) < 0.1 * moves(way.frames):
        raise Unknown("a description does not suit what was heard")
    some = [heard[id(q)][sheet_count(sheet)][0] for q, _ in pairs] if count else []
    if count:                           # more exchanges suit now, so a count may have more values
        found.heard = min(found.heard[0], *some), max(found.heard[1], *some)

    def fit(stuff=()):
        """a text which our compiler takes if there is one, and what it cannot do"""
        best = None
        for finer in (1, 2, 3, 4) if way.code[0].startswith("pulse") else (1,):
            for one in found.forms(way.step):
                out = [ranged(x, min(some), max(some), True) if "count:" in x else x for x in [*told_by(one, finer), *stuff]]
                times = Numbers(roles, pairs, (1 + way.code[0].startswith(("manchester", "biphase"))) / finer)
                text, stop = fitted(lambda high: written([x.format(after=f"{times.soon}..{times.late}") for x in out] + times.lines(), high),
                                    found.heard, times)
                if not stop and times.missed:       # another reading may end a request earlier
                    stop = "an answer may come before our chip listens"
                rank = bool(stop), highest("\n".join(out)) - highest(text), (times.soon or 0) / finer
                if best is None or rank < best[2]:
                    best = text, stop, rank
                if not stop and not times.tight and not rank[1]:        # another form cannot listen earlier or send more words
                    break
            if not times.tight and "an answer may come" not in stop and "too slow" not in stop:     # finer units change nothing else
                break
        return best[:2]

    best = fit()
    kind = way.code[0].split()[0]
    if best[1] and kind in ("plain", "flip") and not way.stuff:      # clocks so far apart need stuffed bits, also if none came so far
        rows = [way.read(f).text for p in pairs for f in p if f]
        run = max(len(m) for r in rows for m in re.findall("0+|1+" if kind == "plain" else f"{way.fill}+", r))
        for n in range(MOST, run, -1):
            other = fit([f"stuff   {n} " + ("equal" if kind == "plain" else "ones" if way.fill == "1" else "zeros")])
            if not other[1]:
                return other
    return best


def sheet_count(sheet):
    """name of a field which tells how many words follow"""
    for f in sheet.send + sheet.reply:
        if f.times and f.times[0]:
            return f.times[0]
    raise Unknown("no field tells how long a frame is")


def learn(lines):
    turned.SEEN.clear()
    rule.KNOWN.clear()
    levels.loose.cache_clear()
    levels.flips.cache_clear()
    roles = Roles(windows(lines))
    return without_clock(roles) if roles.clock is None else with_clock(roles)


def main():
    with open(sys.argv[1]) as f:
        lines = f.read().splitlines()
    try:
        print(learn(lines), end="")
    except Unknown as e:
        print(f"# {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
