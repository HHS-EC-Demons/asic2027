#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""cuts frames into fields of our language, once it is known what their bits do"""

import re

from checks import pieces
from rule import PIECE, PLACES, WIDE, Unknown, columns, moving, number


class Item:
    """a field of a frame, `src` tells where an answer gets it from"""

    def __init__(self, name, bits, times="", value=None, src="", span=None):
        self.name, self.bits, self.times, self.value, self.src, self.span = name, bits, times, value, src, span

    def __str__(self):
        tail = f"={self.src}" if self.src else f"={self.value}" if self.value is not None else ""
        return f"{self.name}:{self.bits}{self.times}{tail}"


class Range:
    """a count with more values than were heard, since a longest frame may not have come yet

    `room` tells how many bits of an exchange fit a tape, as longer ones never come as a whole, `tight` takes no zeros above it"""

    def __init__(self, ask, count, low, step, least, room=None, tight=False):
        still = quiet(ask)
        a, b = count.at, count.at + count.bits
        if step > 1:
            a, b = a // step * step, -(-b // step) * step
        elif ask.may is not None:
            if b > max(ask.may):
                raise Unknown("a count stands behind all fields")
            a, b = max(p for p in ask.may if p <= a), min(p for p in ask.may if p >= b)
        values = [number(r[a:b], low) for r in ask.rows]
        self.heard = few, most = min(values), max(values)
        more = count.values[0] - values[0]

        def heard(v):
            """share of frames with this count which fit"""
            return max(0, 1 - (sum(count.base) + sum(count.each) * (v + more)) / room) if room else 1

        each = len(values) / max(sum(map(heard, range(few, most + 1))), 0.5)
        self.high, left = most, 8               # 1 of 3,000 times a longest one lies above this
        while left > 0 and self.high < 255:
            self.high += 1
            share = heard(self.high)
            left -= each * share
            if not share:
                self.high = 255
        rare = 0.005 ** (1 / len(values))
        self.low = 0 if few == 1 and rare < 1 - 1 / most else few if few < 2 else max(few - int((most - few + 1) / rare - most + few), 0)
        self.low = max(self.low, least - more)
        self.grown = False
        while b - a < self.high.bit_length() and step == 1 and ask.may is None and not tight:
            at = b if low else a - 1            # zeros above a count belong to it
            if not 0 <= at < ask.head or not still[at] or ask.rows[0][at] == "1" or (b if low else a) in ask.must:
                break
            a, b = (a, b + 1) if low else (a - 1, b)
            self.grown = True
        self.wish, self.high = self.high, min(self.high, (1 << b - a) - 1)      # a field may be too short for what we expect
        self.a, self.b = a, b
        self.add = more
        if any(v + self.add != c for v, c in zip(values, count.values)):
            raise Unknown("a count shares its field with other bits")


def quiet(side):
    every = (1 << len(side.rows)) - 1
    return [c in (0, every) for c in columns(side.rows, side.head)]


class Cuts:
    """places where fields of a head end"""

    def __init__(self, side, low, step, weights, k, still):
        self.side, self.low, self.step, self.still = side, low, step, still
        self.at = {0, side.head} | {p for p in side.must if p < side.head}
        self.solid = []                 # numbers nobody may cut
        self.weights = weights
        self.unit = k if weights else step
        for j in range(1, side.head):
            if self.still[j] != self.still[j - 1]:
                if side.may is None or j in side.may:
                    self.at.add(j)
            elif weights and not self.still[j]:
                x, y = weights[j - 1], weights[j]
                if (y != (x + 1) % k) if low else (x != (y + 1) % k):
                    self.at.add(j)

    def keep(self, a, b):
        """one number from a to b"""
        self.solid.append((a, b))
        self.at = {p for p in self.at if not a < p < b or p in self.side.must} | {a, b}

    def allows(self, p):
        """may a field have its lowest bit at this end"""
        if self.side.may is not None:
            return p in self.side.may
        if not self.weights:
            return p % self.step == 0
        i = p if self.low else p - 1
        return not 0 <= i < self.side.head or self.still[i] or self.weights[i] == 0

    def broken(self):
        if any(a < p < b for a, b in self.solid for p in self.at):
            return True
        return not self.at <= self.side.may if self.side.may is not None else any(p % self.step for p in self.at)

    def spans(self):
        ends = sorted(self.at)
        return list(zip(ends, ends[1:]))


def join(ask, say, links):
    """a cut in a copy is a cut in what was copied"""
    while True:
        size = len(ask.at) + len(say.at)
        for k in links:
            for t in range(k.bits + 1):
                if k.to + t in say.at or k.at + t in ask.at:
                    say.at.add(k.to + t)
                    ask.at.add(k.at + t)
        if len(ask.at) + len(say.at) == size:
            return


def shorten(cuts, a, b, flips=""):
    """cuts a long piece, into parts of one size if all of it repeats"""
    n, unit = b - a, cuts.unit
    best = max(PIECE // unit * unit, unit)
    size = best
    if n > 2 * PIECE:
        for w in [*range(best, 5, -1), *range(best + 1, WIDE + 1), 5, 4, 3]:    # many tiny words keep a host busy
            if n % w == 0 and w % unit == 0 and all(flips[i] == flips[i + w] for i in range(len(flips) - w)):
                size = w
                break
    marks = range(a + size, b, size) if cuts.low else range(b - size, a, -size)
    cuts.at |= set(marks)


class Plan:
    """fields of both frames, `echo` tells how repeated words of an answer follow these of a request"""

    def __init__(self, ask, say, low, step, count, links, reads, echo, weights, k):
        self.ask, self.say, self.low, self.links = ask, say, low, links
        self.reads, self.echo, self.count = reads, echo, count
        still, same = [not x for x in moving(ask)], quiet(say) if say else None
        for link in links:              # what may change in a request may change in its copy
            for t in range(link.bits if link.kind == "xor" else 0):
                same[link.to + t] &= still[link.at + t]
        q = self.q = Cuts(ask, low, step, weights[0], k, still)
        a = self.a = Cuts(say, low, step, weights[1], k, same) if say else None
        if count:
            q.keep(count.a, count.b)
        if reads:                       # a place is low bits of a number, what stands above does not count
            q.at.add(reads.at if low else reads.at + reads.size)
            q.solid.append((reads.at, reads.at + reads.size))
            if reads.size < PLACES:
                q.at.add(reads.at + reads.size if low else reads.at)
            end = reads.to + reads.times * reads.bits
            a.at = {p for p in a.at if not reads.to < p < end} | {reads.to, end}
        for link in links:
            if link.kind == "sum":
                self.lower(link)
        for link in links:
            if link.kind == "sum":
                q.keep(link.at, link.at + link.bits)
                a.keep(link.to, link.to + link.bits)
            else:
                a.at |= {link.to, link.to + link.bits}
        if say:
            self.join()
        self.fit()

    def lower(self, link):
        """zeros at a low end of what is added leave lowest bits as these were, but all belong to one number"""
        low = self.low
        while True:
            at, to = (link.at, link.to) if low else (link.at + link.bits, link.to + link.bits)
            if self.q.allows(at) and self.a.allows(to):
                return
            at, to = (at - 1, to - 1) if low else (at, to)
            other = next((x for x in self.links if x.to <= to < x.to + x.bits and x.at - x.to == at - to and
                          (x.add[to - x.to] == "0" if x.kind == "xor" else x.spare)), None)
            if not other or link.bits == PIECE:
                raise Unknown("a number of an answer starts at a place where no field starts")
            other.bits -= 1
            if other.kind == "sum":     # its highest bit, as no carry got there
                other.spare -= 1
            else:
                other.add = other.add[:-1] if low else other.add[1:]
            if low:
                link.at, link.to = at, to
            else:
                other.at, other.to = other.at + 1, other.to + 1
            link.bits += 1
            link.add <<= 1

    def join(self):
        join(self.q, self.a, self.links)
        if self.reads:
            end = self.reads.to + self.reads.times * self.reads.bits
            self.a.at = {p for p in self.a.at if not self.reads.to < p < end}
        if self.q.broken() or self.a.broken():
            raise Unknown("two rules cut one number at two places")

    def fit(self):
        """no field is longer than our language allows, and long ones fall into parts of one size"""
        source = {link.at + t: link.add[t] for link in self.links if link.kind == "xor" for t in range(link.bits)}
        for a, b in self.q.spans():
            if b - a > PIECE and (a, b) not in self.q.solid and self.q.side.may is None:
                flips = "".join(source.get(p, "") for p in range(a, b))
                shorten(self.q, a, b, flips if len(flips) == b - a else "")
        if self.say:
            self.join()
            for a, b in self.a.spans():
                memory = self.reads and self.reads.to <= a < self.reads.to + self.reads.times * self.reads.bits
                solid = self.q.side.may is not None and any(k.to < b and a < k.to + k.bits for k in self.links)     # a copy of a field nobody may cut
                if b - a > PIECE and not memory and not solid and (a, b) not in self.a.solid and self.a.side.may is None:
                    shorten(self.a, a, b)
            self.join()

    # ---- names ----
    def items(self):
        """both frames as lists of fields"""
        rows, low = self.ask.rows, self.low
        ask, names, n, fixed = [], {}, 0, 0
        for a, b in self.q.spans():
            if self.count and a == self.count.a:
                item = Item("count", b - a, value=f"{self.count.low}..{self.count.high}")
            elif all(self.q.still[a:b]):
                fixed += 1
                item = Item(f"fix{fixed}", b - a, value=number(rows[0][a:b], low))
            elif self.reads and a <= self.reads.at < b:
                item = Item("place", b - a)
            else:
                n += 1
                item = Item(f"any{n}", b - a)
            item.span = a, b
            names[a, b] = item.name
            ask.append(item)
        if self.ask.each:
            ask.append(Item("word", self.ask.each, self.times(self.ask)))
        if not self.say:
            return ask, []
        return ask, self.answers(names, fixed)

    def times(self, side, more=0):
        if not self.count:
            return f"*{more}"
        return f"*count{more + self.count.add:+d}" if more + self.count.add else "*count"

    def answers(self, names, fixed):
        say, rows, low = [], self.say.rows, self.low
        r = self.reads
        whole = r and self.say.each > 0
        for a, b in self.a.spans():
            if r and a == r.to:
                if not whole:
                    times = f"*{r.times}" if r.times > 1 else ""
                    say.append(Item("got", r.bits, times, src="memory[place]", span=(a, b)))
                continue
            if all(self.a.still[a:b]):
                fixed += 1
                say.append(Item(f"fix{fixed}", b - a, value=number(rows[0][a:b], low), span=(a, b)))
                continue
            link = next(k for k in self.links if k.to <= a and b <= k.to + k.bits)
            at = link.at + a - link.to
            name = names[at, at + b - a]
            if link.kind == "sum":
                src = f"{name}+{link.add}" if link.add else name
            else:
                x = number(link.add[a - link.to:b - link.to], low)
                src = f"{name}^{x}" if x else name
            used, n = {i.name for i in say}, 2
            one = name
            while one in used:
                one, n = f"{name}x{n}", n + 1
            say.append(Item(one, b - a, src=src, span=(a, b)))
        if self.say.each:
            if whole:
                say.append(Item("got", r.bits, self.times(self.say, r.times), src="memory[place]"))
            else:
                kind, x = self.echo
                src = "word" + (f"{'^' if kind == 'xor' else '+'}{x}" if x else "")
                say.append(Item("word", self.say.each, self.times(self.say), src=src))
        return say


def grouped(send, reply):
    """fields of one size which follow each other are a repeated word, also in an answer which holds all of these"""
    if any(i.times for i in send):
        return send, reply
    runs, run = [[]], []
    for i in send:
        if i.name.startswith("any") and run and run[-1].bits == i.bits:
            run.append(i)
        else:
            run = [i] if i.name.startswith("any") else []
            runs.append(run)
    run = max(runs, key=len)
    if len(run) < 3:
        return send, reply
    at, n = send.index(run[0]), len(run)
    names = {i.name: k for k, i in enumerate(run)}

    def asked(i):
        """which of these an answer holds, and what it does with that"""
        name = re.split("[+^]", i.src)[0]
        return (names[name], i.src[len(name):], i.bits) if name in names else None

    said = [asked(i) for i in reply]
    word = Item("word", run[0].bits, f"*{n}")
    if any(said):
        first = next(k for k, x in enumerate(said) if x)
        if said[first:first + n] != [(k, said[first][1], word.bits) for k in range(n)] or any(said[first + n:]) or any(i.times for i in reply):
            return send, reply
        reply = [*reply[:first], Item("word", word.bits, word.times, src="word" + said[first][1]), *reply[first + n:]]
    return [*send[:at], word, *send[at + n:]], reply


def asked(item):
    """which field of a request comes back in an answer, and what is done with it"""
    m = re.fullmatch(r"(\w+?)(?:([+^])(\d+))?", item.src)
    return (m[1], m[2] or "^", int(m[3] or 0)) if m else ("", "^", 0)


def done(parts, x, y, low):
    """what is done with all bits from x to y as one number, None if no single xor or sum does this"""
    add, turned = None, ""
    for a, b, kind, value in parts:
        if b <= x or a >= y:
            continue
        if kind == "+":
            if add is not None or a < x or b > y or (b < y if low else a > x):     # what it carries has to end here
                return None
            add, value = value << (a - x if low else y - b), 0
        bits = f"{value:0{b - a}b}"
        turned += (bits[::-1] if low else bits)[max(x - a, 0):y - a]
    if add is None:
        return "^", number(turned, low)
    return None if "1" in turned else ("+", add)


def packed(send, reply, low, step, k):
    """same frames with many of these bits in one repeated word, as short programs need few fields, None if nothing repeats

    a sum cuts each field into pieces of k bits, 0 if no check depends on this"""
    best, names, said = None, [i.name for i in send], [asked(i) for i in reply]
    if any(i.times for i in send):
        return joined(send, reply, names, said)
    ends, runs = [0], []
    for n, i in enumerate(send):
        ends.append(ends[-1] + i.bits)
        if i.name.startswith("any"):
            runs += [(m, n + 1) for m in range(n - 1, -1, -1) if all(x.startswith("any") for x in names[m:n])]
    for first, last in runs:
        x, y = ends[first], ends[last]
        at = [j for j, (name, _, _) in enumerate(said) if name in names[first:last]]
        if at and ([said[j][0] for j in at] != names[first:last] or at[-1] - at[0] + 1 != len(at) or any(i.times for i in reply)):
            continue
        parts = [(ends[first + n], ends[first + n + 1], *said[j][1:]) for n, j in enumerate(at)]
        low_ends = {(a + j if low else b - 1 - j) for a, b in zip(ends[first:last], ends[first + 1:]) for j in range(0, b - a, k)} if k else None
        for w in range(max(step, 3), min(WIDE, (y - x) // 2) + 1):
            if (y - x) % w or w % step or k and {(a + j if low else a + w - 1 - j) for a in range(x, y, w) for j in range(0, w, k)} != low_ends:
                continue
            how = {done(parts, a, a + w, low) for a in range(x, y, w)}
            if len(how) == 1 and None not in how:
                rank = len(send) - (last - first), w > PIECE, -w
                if best is None or rank < best[0]:
                    best = rank, first, last, at, w, f"*{(y - x) // w}", *how
    if not best:
        return None
    _, first, last, at, w, times, (kind, value) = best
    word = Item("word", w, times, src="word" + (f"{kind}{value}" if value else ""))
    return [*send[:first], Item("word", w, times), *send[last:]], [*reply[:at[0]], word, *reply[at[-1] + 1:]] if at else reply


def joined(send, reply, names, said):
    """a field in front of repeated words which is one of these"""
    n = next(j for j, i in enumerate(send) if i.times)
    word, one = send[n], send[n - 1]
    if not n or not one.name.startswith("any") or one.bits != word.bits:
        return None
    at = [j for j, (name, _, _) in enumerate(said) if name == one.name]
    also = [j for j, (name, _, _) in enumerate(said) if name == "word"]
    if len(at) != len(also) or at and (len(at) > 1 or at[0] + 1 != also[0] or said[at[0]][1:] != said[also[0]][1:]):
        return None

    def more(item):
        head, add = re.fullmatch(r"(\*(?:count)?)([+-]?\d+)?", item.times).groups()
        new = int(add or 0) + 1
        times = f"{head}{new:+d}" if "count" in head and new else head if "count" in head else f"{head}{new}"
        return Item(item.name, item.bits, times, src=item.src)

    return [*send[:n - 1], more(word), *send[n + 1:]], [*reply[:at[0]], more(reply[also[0]]), *reply[also[0] + 1:]] if at else reply


def spans(items, side, e):
    """first and last place of each number in frame e"""
    out, at = [], 0
    for i in items:
        if i.span:
            at = i.span[1]
            out += [(p, p + i.bits) for p in range(i.span[0], at, i.bits)]
    if side.each:
        end = len(side.rows[e]) - side.check
        out += [(p, p + side.each) for p in range(at, end, side.each)]
    return out


def summed(check, items, side, low):
    """first values which would make each frame right"""
    k, out = check.bits, set()
    for e, row in enumerate(side.rows):
        x = 0
        for a, b in spans(items, side, e):
            v = pieces(number(row[a:b], low), k, check.kind)
            x = x ^ v if check.kind == "xor" else x + v
        c = number(row[-k:], low)
        out.add((c ^ x if check.kind == "xor" else (-c if check.minus else c) - x) & (1 << k) - 1)
    return out


def recuts(bits, k, kind, low, step):
    """what a stretch of constant bits may add, for each way to cut it into fields"""
    n, best = len(bits), {(0, 0): ()}       # place and sum
    last = dict(best)
    for _ in range(3):
        new = {}
        for (a, x), cuts in last.items():
            for b in range(a + step, min(n, a + WIDE) + 1, step):
                v = pieces(number(bits[a:b], low), k, kind)
                at = b, (x ^ v if kind == "xor" else x + v & (1 << k) - 1)
                if at not in best:
                    best[at] = new[at] = (*cuts, b)
        last = new
    return {x: cuts for (a, x), cuts in best.items() if a == n}


def settle(check, sides, low, step):
    """one first value for requests and answers, constant bits may be cut in other ways to get there

    sides hold items and frames of each direction with this check"""
    k, kind = check.bits, check.kind
    choices = []
    for items, side in sides:
        inits = summed(check, items, side, low)
        if len(inits) > 1:
            raise Unknown("a check does not suit all fields")
        init = inits.pop()
        still, options = [], {init: ()}
        for i in items:                     # constant fields next to each other can be cut anew
            if i.value is not None and i.name != "count" and i.span:
                if still and still[-1][1] == i.span[0]:
                    still[-1] = still[-1][0], i.span[1]
                else:
                    still.append(i.span)
        if side.may is None:
            for a, b in still:
                now = 0
                for i in items:
                    if i.span and a <= i.span[0] < b:
                        v = pieces(i.value, k, kind)
                        now = now ^ v if kind == "xor" else now + v
                new = {}
                for x, cuts in recuts(side.rows[0][a:b], k, kind, low, step).items():
                    for had, others in options.items():
                        to = (had ^ now ^ x if kind == "xor" else had + now - x) & (1 << k) - 1
                        if to not in new:
                            new[to] = (*others, *[a + c for c in cuts])
                    if len(new) > 1 << 16:
                        break
                options = new
        choices.append(options)
    both = [x for x in choices[0] if all(x in c for c in choices[1:])]
    if not both:
        return None
    init = min(both, key=lambda x: (sum(len(c[x]) for c in choices), x != 0, x))
    return init, [c[init] for c in choices]


def cut_anew(items, cuts, side, low):
    """constant fields with other ends"""
    out, n, at = [], 0, 0
    for i in items:
        if not (i.span and i.value is not None and i.name != "count"):
            out.append(i)
            continue
        a, b = i.span
        a = max(a, at)
        while a < b:
            n += 1
            at = min(c for c in cuts if c > a)
            out.append(Item(f"fix{n}", at - a, value=number(side.rows[0][a:at], low), span=(a, at)))
            a = at
    return out
