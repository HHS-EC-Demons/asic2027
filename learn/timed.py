#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bits of wires without a clock, told from how long each level lasts"""

from bisect import bisect_right
from collections import Counter
from functools import cached_property

from rule import Unknown

CLK = 60e6
STRAY = 0.32            # an edge may stand so many units away from its place, two of them stray and a clock is off
LONGEST = 20            # units of a longest character with its stop bits


class Frame:
    """what one side says in one go, `bits` in order of time"""

    def __init__(self, wire, window, start, unit, units, bits, more, after):
        self.wire, self.window = wire, window
        self.start, self.unit = start, unit         # clocks
        self.units, self.bits = units, bits         # length and bits known for sure
        self.more = more                            # bits which may follow without a level change
        self.after = after                          # clock of an edge behind it

    @property
    def end(self):
        return self.start + self.units * self.unit

    @cached_property
    def changes(self):
        return self.window.changes(self.wire, self.start - self.unit / 2, self.after)


def first_class(values):
    """middle of a group of shortest times"""
    s = sorted(values)
    i = 1
    while i < len(s) and s[i] - s[i - 1] <= 0.06 * s[0] + (70 if s[i] > 2048 else 1.5):
        i += 1
    if i < 4:                           # a few stray too far for a group
        i = bisect_right(s, 1.45 * s[0])
    return sum(s[:i]) / i


def units_of(marks, spaces):
    """clocks of a unit, so times are whole units, give or take a fifth, likely ones first"""
    firsts, others = [], []
    for small in (first_class(marks), first_class(spaces)):
        out = firsts
        for n in range(1, 9):
            u = small / n
            near = [t / u for t in marks + spaces if t < 9 * u]
            good = sum(abs(x - max(1, round(x))) <= 0.23 + 0.02 * x + 2 / u for x in near)
            if len(near) > 0.05 * len(marks + spaces) and good > 0.93 * len(near):
                whole = [(t, max(1, round(t / u))) for t in marks + spaces if t < 9 * u]
                out.append(sum(t for t, _ in whole) / sum(k for _, k in whole))
                out = others
    if not firsts:
        raise Unknown("times between level changes are no multiples of one unit")
    return sorted(firsts, reverse=True) + sorted(others, reverse=True)


def fit(times, places):
    """a line through edges, returns clock of place 0, clocks of a unit and how far edges stray"""
    n = len(times)
    if n < 2 or places[0] == places[-1]:
        return None
    mt, mp = sum(times) / n, sum(places) / n
    pp = sum((p - mp) ** 2 for p in places)
    u = sum((t - mt) * (p - mp) for t, p in zip(times, places)) / pp
    start = mt - u * mp
    return start, u, max(abs(t - start - u * p) for t, p in zip(times, places)) / u


class Timed:
    """edges of data wires, cut where a line rests for long"""

    def __init__(self, roles):
        self.roles = roles
        last = sorted((b[0] - a[0], a[1]) for w in roles.windows for d in roles.data
                      for a, b in zip(w.wires[d], w.wires[d][1:]))[-10:]
        self.rest = Counter(v for _, v in last).most_common(1)[0][0]
        self.marks, self.spaces = [], []
        for w in roles.windows:
            for d in roles.data:
                e = w.wires[d]
                for a, b in zip(e[1:], e[2:]):
                    (self.spaces if a[1] == self.rest else self.marks).append(b[0] - a[0])
        if len(self.marks) < 20 or len(self.spaces) < 20:
            raise Unknown("too few level changes")
        self.units = units_of(self.marks, self.spaces)
        self.unit = self.units[0]

    def bursts(self, most, joined=()):
        """clocks of edges without a rest of more than `most` units, first one leaves rest, with clock of an edge behind

        no burst starts at a clock in `joined`"""
        for w in self.roles.windows:
            for d in self.roles.data:
                e = w.wires[d]
                i = 1
                last = w.start
                while i < len(e):
                    if e[i][1] == self.rest:
                        last, i = e[i][0], i + 1
                        continue
                    j = i
                    while j + 2 < len(e) and (e[j + 2][0] - e[j + 1][0] <= most * self.unit or e[j + 2][0] in joined):
                        j += 2
                    whole = e[i][0] - last > most * self.unit and j + 1 < len(e)
                    after = e[j + 2][0] if j + 2 < len(e) else w.end
                    if whole and after - e[j + 1][0] > most * self.unit:
                        yield d, w, [t for t, _ in e[i:j + 2]], after
                    if j + 1 >= len(e):
                        break
                    last, i = e[j + 1][0], j + 2


# ---- manchester and biphase ----
def halves(talk):
    """each bit has two halves, an edge in every middle or at every start, yields code, its opposite and frames"""
    counts = Counter(min(round(m / talk.unit), 9) for m in talk.marks)
    if counts[1] + counts[2] < 0.99 * sum(counts.values()):
        return
    seen = []
    for d, w, times, after in talk.bursts(2.6):
        places, p = [0], 0
        for a, b in zip(times, times[1:]):
            p += max(1, round((b - a) / talk.unit))
            places.append(p)
        got = fit(times, places)
        if got and got[2] < STRAY:
            seen.append((d, w, got, set(places), places[-1], after))
    for shift in (0, 1):                # a first edge is a start of a bit, or its middle
        frames = []
        for d, w, (start, unit, _), there, last, after in seen:
            if all(p in there for p in range(1 - shift, last + 1, 2)):
                n = (last + shift + 1) // 2
                bits, level = "", talk.rest if shift else 1 - talk.rest
                for i in range(n):
                    if i and 2 * i - shift in there:
                        level ^= 1
                    level ^= 1
                    bits += str(level)
                frames.append(Frame(d, w, start - shift * unit, unit, 2 * n, bits, 0, after))
        if len(frames) > 0.9 * len(seen) > 0:
            yield ["manchester rise"], ["manchester fall"], frames
    frames = []
    for d, w, (start, unit, _), there, last, after in seen:
        if all(p in there for p in range(0, last + 1, 2)):
            n = (last + 1) // 2
            bits = "".join(str(int(2 * i + 1 in there)) for i in range(n))
            frames.append(Frame(d, w, start, unit, 2 * n, bits, 1 - last % 2, after))
    if len(frames) > 0.9 * len(seen) > 0:
        yield ["biphase 1"], ["biphase 0"], frames


# ---- marks and spaces ----
def pulses(talk):
    """a mark and a space for each bit, of two kinds, maybe after a longer pair and with a last mark"""
    done = []
    for part, u in [(1, u) for u in talk.units] + [(n, talk.unit / n) for n in (2, 3)]:     # a longer pair may tell of a smaller unit
        got = marked(talk, u, part) if all(abs(u / v - 1) > 0.03 for v in done) else None
        done.append(u)
        if got:
            yield got
            (code, *lead), (opposite, *_), frames = got
            firsts = {f.bits[0] for f in frames}
            if not lead and len(firsts) == 1:       # a lead may look like a bit
                first = code.split()[1:3] if firsts == {"0"} else code.split()[3:5]
                lead = "lead    " + " ".join(first)
                yield [code, lead], [opposite, lead], [Frame(f.wire, f.window, f.start, f.unit, f.units, f.bits[1:], 0, f.after) for f in frames]
            return


def marked(talk, u, part_of):
    rows = []                           # clock, mark and space of each wire of each window
    for w in talk.roles.windows:
        for d in talk.roles.data:
            e = w.wires[d]
            first = 1 if len(e) > 1 and e[1][1] != talk.rest else 2
            row = [(e[i][0], e[i + 1][0], e[i + 2][0] if i + 2 < len(e) else None) for i in range(first, len(e) - 1, 2)]
            rows.append((d, w, row, len(e) > first and (len(e) - first) % 2))
    pairs = Counter()
    for _, _, row, _ in rows:
        for a, b, c in row:
            if c and c - b < 12.5 * u:
                pairs[round((b - a) / u), round((c - b) / u)] += 1
    if len(pairs) < 2:
        return None
    kinds = [k for k, _ in pairs.most_common(2)]
    kinds.sort()

    def near(clocks, n):
        return abs(clocks / u - n) <= 0.3 + 0.035 * n + 1.5 / u

    def like(a, b, c, kind):
        return near(b - a, kind[0]) and near(c - b, kind[1])

    others, rests, short = Counter(), 0, 0
    longest = max(k[1] for k in kinds) + 1.5
    for _, _, row, _ in rows:
        for a, b, c in row:
            if c and not any(like(a, b, c, k) for k in kinds):
                rests += c - b > longest * u
                short += c - b <= longest * u
                if c - b < 12.5 * u:
                    others[round((b - a) / u), round((c - b) / u)] += 1
    lead = None
    if others:
        first, _ = others.most_common(1)[0]
        alike = sum(n for k, n in others.items() if near(k[0] * u, first[0]) and near(k[1] * u, first[1]))
        if alike > 0.4 * rests:
            lead = first

    def rest(a, b, c):
        """is this a pause, an answer may come sooner than a longest space of a bit ends"""
        return c - b > longest * u or short <= rests and not any(like(a, b, c, k) for k in kinds)

    frames, ends, broken, plain, far = [], Counter(), 0, 0, 0
    for d, w, row, cut in rows:
        heads = [bool(c and lead and like(a, b, c, lead)) for a, b, c in row] + [False]
        starts = [i for i in range(len(row)) if (heads[i] and not heads[i + 1] if lead else i and rest(*row[i - 1]))]
        for i, j in zip(starts, starts[1:] + [len(row)]):
            part = row[i + bool(lead):j]
            if j == len(row) and (cut or not part or w.end - part[-1][1] < longest * u):
                continue
            bits = ""
            for a, b, c in part[:-1]:
                fits = [n for n in (0, 1) if like(a, b, c, kinds[n])]
                bits += str(fits[0]) if len(fits) == 1 else "?"
            if "?" in bits:
                broken += 1
                continue
            a, b, c = last = part[-1]
            far += (c or w.end) - b > longest * u
            plain += bool(c) and any(like(a, b, c, k) for k in kinds)
            ends[round((b - a) / u)] += 1
            frames.append((d, w, row[i][0], part, bits, c or w.end))
    if not frames or 3 * len(frames) < rests - len(rows) or 4 * broken > len(frames) or 2 * plain > len(frames) or 3 * far < len(frames):
        return None
    marks = [k[0] for k in kinds]
    stop = ends.most_common(1)[0][0]
    both = ends[marks[0]] and ends[marks[1]] and ends[marks[0]] + ends[marks[1]] == len(frames)
    if marks[0] != marks[1] and (both or stop == max(marks)):       # a last mark as long as a longer one is a bit
        stop = 0
    out, leads = [], []
    for d, w, start, part, bits, after in frames:
        size = [sum(kinds[int(b)]) for b in bits]
        places, times = [], []
        at = 0
        for (a, b, _), n, bit in zip(part, size, bits):
            places += [at, at + kinds[int(bit)][0]]
            times += [a, b]
            at += n
        a, b, _ = part[-1]
        if stop:
            if not near(b - a, stop) or not bits:
                continue
            places += [at, at + stop]
            at += stop
        else:
            bit = [n for n in (0, 1) if near(b - a, marks[n])]
            if len(bit) != 1:
                continue
            bits += str(bit[0])
            places += [at, at + marks[bit[0]]]
            at += sum(kinds[bit[0]])
        got = fit(times + [a, b], places)
        if not got or got[2] > 2 * STRAY:
            continue
        if lead:
            leads.append(((part[0][0] - start) / got[1], (row_mark(part, start, w, d)) / got[1]))
        out.append(Frame(d, w, start, got[1], round((got[0] - start) / got[1]) + at, bits, 0, after))
    if len(out) < 0.8 * len(frames):
        return None
    head, mark, both = [], 0, 0
    if lead:
        both, mark = (sum(x) / len(leads) for x in zip(*leads))
        if max(abs(both - round(both)), abs(mark - round(mark))) > 0.2:
            return None                     # a mean is precise, so a unit is smaller
        mark = round(mark)
        head = [f"lead    {mark} {round(both) - mark}"]
    if part_of > 1 and all(n % part_of == 0 for n in (*sum(kinds, ()), mark, round(both), stop)):
        return None
    tail = f" stop {stop}" if stop else ""
    (a, b), (c, d) = kinds
    return [f"pulse {a} {b} {c} {d}{tail}", *head], [f"pulse {c} {d} {a} {b}{tail}", *head], out


def row_mark(part, start, window, wire):
    """clocks of a first mark"""
    return next(t for t, _ in window.wires[wire] if t > start) - start


# ---- characters ----
def characters(talk):
    """a start bit, then bits and rest, all of one length"""
    u, rest, best = talk.unit, talk.rest, None
    for long in range(5, LONGEST + 1):
        frames, links, near, wrong = [], 0, 0, 0
        for w in talk.roles.windows:
            for d in talk.roles.data:
                e = w.wires[d]
                i, frame, last = 1, None, w.start
                while i < len(e):
                    if e[i][1] == rest:
                        last, i = e[i][0], i + 1
                        continue
                    t = e[i][0]
                    if t + long * u > w.end:
                        frame = None
                        break
                    if frame and t - frame[2] < (long + 0.45) * u:
                        links += 1
                    else:
                        near += bool(frame) and t - frame[2] < (long + 2.5) * u
                        if frame and frame[3]:
                            frames.append((*frame, t))
                        frame = [d, w, t, t - last > long * u or frame and frame[3], []]
                    frame[2] = t
                    levels, k = "", i
                    for x in range(1, long):
                        while k + 1 < len(e) and e[k + 1][0] <= t + (x + 0.5) * u:
                            k += 1
                        levels += "1" if e[k][1] == rest else "0"
                    wrong += bool(frame[3]) and levels[-1] != "1"
                    frame[4].append((t, levels))
                    while k < len(e) and (e[k][0] <= t + (long - 0.5) * u or e[k][1] == rest):
                        last = e[k][0] if e[k][1] == rest else last
                        k += 1
                    i = k
                if frame and frame[3]:
                    frames.append((*frame, w.end))
        if wrong * 200 > sum(len(f[4]) for f in frames) or len(frames) < 4:
            continue
        links *= links > 0.7 * near             # an answer comes at any time, so now and then right behind a character
        if best is None or links > 1.05 * best[0] + 1:      # a pause may end by chance where a longer character would
            best = links, long, frames
    if not best:
        return
    _, long, frames = best
    every = [c for f in frames for _, c in f[4]]
    stop = 1
    while stop < 4 and all(c[-stop - 1] == "1" for c in every):
        stop += 1
    n = long - 1 - stop
    for odd in (0, 1, None):
        if n < 3 + (odd is not None) or odd is not None and any(c[:n].count("1") & 1 != odd for c in every):
            continue
        char = n - (odd is not None)
        out = []
        for d, w, _, _, chars, after in frames:
            times, places = [], []
            edges = iter(w.wires[d])
            e = next(edges)
            for i, (t, c) in enumerate(chars):      # every edge of a character tells how long a bit is
                for x, (a, b) in enumerate(zip("10" + c, "0" + c)):
                    if a != b:
                        while e and e[0] < t + (x - 0.5) * u:
                            e = next(edges, None)
                        if e:
                            times.append(e[0])
                            places.append(i * long + x)
            got = fit(times, places) or (chars[0][0], u, 0)
            out.append(Frame(d, w, got[0], got[1], long * len(chars), "".join(c[:char] for _, c in chars), 0, after))
        text = [f"uart {char} stop {stop}"] + ([f"parity  {'odd' if odd else 'even'}"] if odd is not None else [])
        yield text, None, out
