#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""an exam for a learned description, our chip takes one side and a model of a true protocol takes another

values are drawn from all a true description allows, also if nobody has heard these
a learned description may cut a frame into other fields, so each frame goes from true values to bits to learned values,
and a frame which has no place in both is a mistake of a learned description without any run
"""

import random

from bits import CLK, Stream, Wrong, answer, decode, encode, follows, runs, shapes, times, unit
from ours import ROLES, answers, rests
from sheet import Sheet

GOOD, BROKEN, OTHER, SILENT = range(4)      # as in invented/bench.cpp
SPARE = 0.25                                # bits a pause may be shorter


# ---- what a host sees ----
def words(fields, v):
    """values as words of 16 bits, a host gets no constants"""
    out = []
    for f in fields:
        if f.name and (f.times or f.value is None):
            for x in v[f.name]:
                out += [x & 0xFFFF] + [x >> 16] * (f.bits > 16)
    return out


def counts(sheet):
    return {f.times[0] for f in sheet.send + sheet.reply if f.times}


def draw(sheet, turn, rnd):
    """values of a frame, fewest words first, then most, then fewest again, then any"""
    v = {}
    for f in sheet.send:
        if not f.name:
            continue
        if f.times:
            v[f.name] = [rnd.getrandbits(f.bits) for _ in range(times(f, v))]
        elif f.value is not None:
            v[f.name] = [f.value]
        elif f.name in counts(sheet) and turn < 3:
            v[f.name] = [(f.low, f.high, f.low)[turn]]
        else:
            v[f.name] = [rnd.randint(f.low, f.high)]
    return v


def kinds(sheet, role):
    """exchanges of an exam, a check has to notice one wrong bit, a device a wrong constant and a controller an answer which never comes"""
    judged = sheet.send if role == "device" else sheet.reply
    out = [GOOD] * 4
    if judged and (sheet.parity is not None or any(not f.name for f in judged)):
        out += [BROKEN, GOOD]
    if any(f.name and not f.times and f.value is not None for f in sheet.send) if role == "device" else sheet.reply:
        out += [OTHER if role == "device" else SILENT, GOOD]
    return out


def soft(sheet, role, v):
    """is there a word whose bits may go wrong, a count is none since a frame then has another length"""
    return any(not f.name or f.name not in counts(sheet) and times(f, v) for f in (sheet.send if role == "device" else sheet.reply))


# ---- from one description to another ----
class Pair:
    """a true and a learned description of one line, with clocks of both strangers"""

    def __init__(self, true, learned, scale=1.0):
        self.true, self.learned, self.scale = true, learned, scale
        if true.wires != learned.wires:
            raise Wrong("other wires")
        if true.rest != learned.rest or (true.code == "clock") != (learned.code == "clock"):
            raise Wrong("another code")
        if true.code == "clock" and true.kind != learned.kind:
            raise Wrong("another edge")
        if bool(true.reply) != bool(learned.reply):
            raise Wrong("an answer is there in one description only")
        self.clocked, self.shared = true.code == "clock", "back" not in true.wires

    def heard(self, ask, say):
        """what a learned description reads in a request and its answer, both as bits of a true one"""
        t, s = self.true, self.learned
        if self.clocked:
            ask, say = self.cut(ask, say)
            v = decode(s, s.send, ask)
            return v, decode(s, s.reply, say, v) if s.reply else None
        v = decode(s, s.send, Stream(s, runs(t, ask, self.scale)))
        return v, decode(s, s.reply, Stream(s, runs(t, say, 2 - self.scale)), v) if s.reply else None

    def asked(self, v):
        """what a true device reads in a request with these learned values"""
        t, s = self.true, self.learned
        row = encode(s, s.send, v)
        if self.clocked:
            return decode(t, t.send, self.back(row, v))
        return decode(t, t.send, Stream(t, runs(s, row)))

    # ---- clocks of one exchange have no pause where a request ends ----
    def held(self, row):
        """level of a wire behind a request"""
        return "1" if self.shared else row[-1]

    def size(self, sheet, v):
        par = sheet.parity is not None
        return sum(((f.bits if f.name else sheet.check.bits) + par) * times(f, v) for f in sheet.reply)

    def cut(self, ask, say):
        t, s = self.true, self.learned
        if not t.reply:
            return ask, say
        rest = t.after[0] + len(say)
        out, back = ask + self.held(ask) * rest, "1" * (len(ask) + t.after[0]) + say
        line = ask + "1" * t.after[0] + say
        for n in range(1, len(out) + 1):
            row = line if self.shared else out
            try:
                v = decode(s, s.send, row[:n])
            except Wrong:
                continue
            m = n + s.after[0]
            if m + self.size(s, v) != len(out):
                continue
            quiet = line[n:m] if self.shared else back[:m]
            if "0" not in quiet and (self.shared or len(set(out[n - 1:])) == 1):
                return row[:n], (line if self.shared else back)[m:]
        raise Wrong("no place where a request ends")

    def back(self, row, v):
        t, s = self.true, self.learned
        if not s.reply:
            return row
        long = len(row) + s.after[0] + self.size(s, v)
        held = self.held(row) if self.shared or not s.after[0] else str(int(s.rest))        # our chip puts a wire of its own to rest
        out = row + held * (long - len(row))
        for n in range(1, long + 1):
            try:
                w = decode(t, t.send, out[:n])
            except Wrong:
                continue
            if n + t.after[0] + self.size(t, w) == long:
                return out[:n]
        raise Wrong("no place where a request ends")


    # ---- frames with a mistake ----
    def takes(self, ask):
        """would a learned description read this request"""
        t, s = self.true, self.learned
        try:
            if not self.clocked:
                decode(s, s.send, Stream(s, runs(t, ask, self.scale)))
                return True
        except Wrong as e:
            return str(e) in ("long", "stop")       # our chip answers whatever ends a frame
        row = ask + self.held(ask) * (len(ask) if s.reply else 0)
        for n in range(1 if s.reply else len(ask), len(row) + 1):
            try:
                decode(s, s.send, row[:n])
                return True
            except Wrong:
                pass
        return False

    def hears(self, ask, say, bad):
        """would a learned description read `bad` where a right answer is `say`"""
        t, s = self.true, self.learned
        v, _ = self.heard(ask, say)
        if self.clocked:
            n = len(self.cut(ask, say)[1])
            bad = ((ask if self.shared else "1" * len(ask)) + "1" * t.after[0] + bad)[-n:]
        try:
            decode(s, s.reply, bad if self.clocked else Stream(s, runs(t, bad, 2 - self.scale)), v)
            return True
        except Wrong as e:
            return not self.clocked and str(e) in ("long", "stop")


class Turn:
    def __init__(self, kind, values, gives, expects):
        self.kind, self.values = kind, values
        self.gives, self.expects = gives, expects       # words from and to a host


def plan(pair, role, seed):
    """all exchanges of one role, words of a true device's memory, and what our chip needs in its own"""
    rnd = random.Random(f"{seed}/{role}")
    t, s = pair.true, pair.learned
    memory, image, out = [rnd.getrandbits(16) for _ in range(64)], {}, []

    def exchange(v):
        row = encode(t, t.send, v)
        return pair.heard(row, encode(t, t.reply, answer(t, v, memory)) if t.reply else "")

    for turn, kind in enumerate(kinds(t, role)):
        v = draw(t, turn, rnd)
        while kind == BROKEN and not soft(t, role, v):
            v = draw(t, turn, rnd)
        if role == "device":
            if kind == OTHER:
                f = rnd.choice([f for f in t.send if f.name and not f.times and f.value is not None])
                v[f.name] = [f.value ^ 1 << rnd.randrange(f.bits)]
            expects = []
            if kind == GOOD:
                w, got = exchange(v)
                if got is not None:
                    follows(s, w, got, image)
                expects = words(s.send, w) or [0]
            out.append(Turn(kind, v, [], expects))
            continue
        w, _ = exchange(v)
        for f in s.send:                    # new values where a learned description has a free choice
            if f.name and f.value is None and f.name not in counts(s):
                w[f.name] = [rnd.getrandbits(f.bits) for _ in w[f.name]]
        v = pair.asked(w)
        expects = [0]
        if t.reply:
            _, got = exchange(v)
            expects += words(s.reply, got)
        if kind == BROKEN:
            expects = [1]
        if kind == SILENT:
            expects = silent(s, w) if pair.clocked else [2]
        out.append(Turn(kind, v, words(s.send, w), expects))
    for p in range(64):
        x, known = image.get(p, (0, 0))
        image[p] = x | rnd.getrandbits(16) & ~known
    return out, memory, [image[p] for p in range(64)]


def hurt(sheet, fields, v, rnd):
    """bits of a frame with one wrong one, not in a count as this would change how long a frame is"""
    out, places = encode(sheet, fields, v), []
    at, par = 0, sheet.parity is not None
    for f in fields:
        n = f.bits if f.name else sheet.check.bits
        step = sheet.char or n
        for _ in v[f.name] if f.name else (0,):
            if not f.name or f.name not in counts(sheet):
                places += [at + i + par * (i // step) for i in range(n)]
            at += n + par * -(-n // step)
    at = rnd.choice(places)
    return out[:at] + "10"[int(out[at])] + out[at + 1:]


def noticed(pair, role, turns, memory, seed):
    """raises Wrong if a learned description takes a frame with a mistake"""
    rnd, t = random.Random(f"{seed}/{role}/wrong"), pair.true
    for turn in turns:
        v = turn.values
        if role == "device" and turn.kind in (BROKEN, OTHER):
            if pair.takes(hurt(t, t.send, v, rnd) if turn.kind == BROKEN else encode(t, t.send, v)):
                raise Wrong("it takes a frame with a mistake")
        elif turn.kind == BROKEN:
            a = answer(t, v, memory)
            if pair.hears(encode(t, t.send, v), encode(t, t.reply, a), hurt(t, t.reply, a, rnd)):
                raise Wrong("it takes an answer with a mistake")


def silent(sheet, v):
    """nobody answers, and with a clock a controller then reads ones"""
    n = sum(((f.bits if f.name else sheet.check.bits) + (sheet.parity is not None)) * times(f, v) for f in sheet.reply)
    try:
        return [0] + words(sheet.reply, decode(sheet, sheet.reply, "1" * n, v))
    except Wrong:
        return [1]


# ---- pauses, for tries without a chip ----
def hidden(sheet, fields, v):
    """clocks of a frame behind its last edge, since bits which look like rest cannot be seen"""
    row = encode(sheet, fields, v)
    return sum(n for _, n in shapes(sheet, row)) * unit(sheet) - sum(n for _, n in runs(sheet, row))


def behind(sheet, fields, v):
    """clocks of a frame behind its last edge"""
    n = 0
    for level, units in reversed(shapes(sheet, encode(sheet, fields, v))):
        if level != sheet.rest:
            break
        n += units
    return n * unit(sheet)


def pauses(pair, role, seed, late, rest):
    """raises Wrong if a rate, a select wire or a pause would fail in bench.cpp, our chip answers `late` bits after a request

    and looks for `rest` bits of silence before a frame"""
    t, s, scale = pair.true, pair.learned, pair.scale
    bit, own = CLK / t.rate, CLK / s.rate
    if pair.clocked and abs(own / bit / scale - 1) > 0.003:
        raise Wrong(f"rate is off by {own / bit / scale:.3f}")
    if bool(t.select) != bool(s.select) or t.select and t.select[0] != s.select[0]:
        raise Wrong("select has another level")
    if role == "controller" and t.select and s.select[1] * own < (t.select[1] - SPARE) * bit:
        raise Wrong(f"select has a lead of {s.select[1]} for {t.select[1]}")
    rnd = random.Random(f"{seed}/pauses")
    memory = [rnd.getrandbits(16) for _ in range(64)]
    for turn in range(6):
        v = draw(t, turn, rnd)
        a = answer(t, v, memory) if t.reply else {}
        w, got = pair.heard(encode(t, t.send, v), encode(t, t.reply, a) if t.reply else "")
        off = 0                         # a learned frame may end earlier or later, as its last bits look like rest
        if not pair.clocked:
            off = (hidden(s, s.send, w) - hidden(t, t.send, v)) / bit
            if t.reply:
                first, last, at = (x * own / bit + off for x in (*s.after, late or 0))
                if role == "controller":
                    if first > t.after[0] + 0.3 or last < t.after[1] - 0.3:
                        raise Wrong(f"it listens from {first:.1f} to {last:.1f} for {t.after}")
                elif late is not None and not t.after[0] - SPARE <= at <= t.after[1] + 0.1:
                    raise Wrong(f"it answers after {at:.1f} bits for {t.after}")
                off = (hidden(s, s.reply, got) - hidden(t, t.reply, a)) / bit
                more = behind(s, s.send, w) - behind(t, t.send, v) if role == "controller" else behind(s, s.reply, got) - behind(t, t.reply, a)
                if pair.shared and more / bit + 0.5 * (s.code != "uart") > 0.7:     # our chip lets go half a bit late
                    raise Wrong(f"it drives a shared wire for {more / bit:.2f} bits too long")
        gap = (rest or s.gap) * own / bit + off * (not t.select)
        if role == "controller":
            if t.select and s.select[2] * own / bit + off < t.select[2] - SPARE:
                raise Wrong(f"select has a lag of {s.select[2] * own / bit + off:.2f} for {t.select[2]}")
            if gap < (t.gap - SPARE) * min(scale, 1):
                raise Wrong(f"a gap of {gap:.2f} for {t.gap}")
        elif rest and gap > t.gap * scale - 0.1 + pair.clocked:
            raise Wrong(f"it rests for {gap:.2f} bits in a gap of {t.gap}")


def paper(true, learned, scale, seed):
    """what fails on each side without a chip, or nothing"""
    out, late = {}, answers(learned) if Sheet(learned).reply else None
    for role in ROLES:
        try:
            pair = Pair(Sheet(true), Sheet(learned), scale)
            pauses(pair, role, seed, late, rests(learned, role))
            turns, memory, _ = plan(pair, role, seed)
            noticed(pair, role, turns, memory, seed)
        except Wrong as e:
            out[role] = str(e)
    return out


# ---- a run on our chip ----
def script(pair, role, seed):
    """lines for bench.cpp, a program for our chip still has to follow"""
    turns, memory, image = plan(pair, role, seed)

    def line(numbers):
        return " ".join(f"{x:x}" for x in numbers)

    # each stranger keeps a clock of its own, and our chip takes a place of one of both
    scale = pair.scale if role == "device" else 2 - pair.scale
    out = [f"role {ROLES.index(role)}", f"scale {scale!r}", f"quick {max(0, 1 - pair.scale)!r}",
           f"seed {random.Random(f'{seed}/{role}/bench').getrandbits(32)}", "memory " + line(memory), "image " + line(image)]
    for t in turns:
        out.append(f"turn {t.kind}")
        out += [f"value {name} {line(x)}" for name, x in t.values.items()]
        out += ["give " + line(t.gives), "expect " + line(t.expects)]
    return out
