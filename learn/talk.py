#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""lets two sides of a described protocol talk, and writes what our recorder hears, without any chip

usage talk.py sheet.txt seed > heard.txt
learn/bench.cpp does this with our Verilog, and this one is for quick tries
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from sheet import Sheet             # noqa: E402

CLK = 60e6
EXCHANGES = 40          # a talk has at least so many exchanges
LEAST, MOST = 0.2, 20   # and lasts so many seconds, where a slow line may end with fewer exchanges
LONGER = 4e-3           # every other pause may be so many seconds longer
READ = 192              # clocks a host takes for a word of tape
STATUS = 1408           # and to look how many there are
TOKEN = 200             # and to ask for a mark
CHUNK = 64              # most words it reads before it looks again
FULL = 511              # so many changes after a mark our program stops its tape
OFTEN = 64              # a host sets a new mark if a last one is so many words old
BEAT = 100000           # clocks of silence until it sets one with a pair of words
AWAY = 15               # levels of ui0 to ui3, which nobody moves


class Side:
    """both sides of a protocol, a controller and a device with a clock of its own"""

    def __init__(self, text, seed):
        s = self.s = Sheet(text)
        self.rnd = random.Random(f"{seed}/talk")
        self.bit = CLK / s.rate
        self.unit = self.bit / 2 if s.code in ("manchester", "biphase", "clock") else self.bit
        self.data = s.wires.index("data")
        self.back = s.wires.index("back") if "back" in s.wires else self.data
        self.shared = bool(s.reply) and self.back == self.data
        self.rest = int(s.rest)
        self.idle = [1 if s.code == "clock" and w != "clock" else self.rest for w in s.wires]
        if s.select:
            self.idle[s.wires.index("select")] = int(not s.select[0])
        self.memory = [self.rnd.getrandbits(16) for _ in range(64)]
        self.par = s.parity
        self.edges = []                 # time, wire, level
        self.said = []                  # values of each exchange, for people who look for a fault

    # ---- values ----
    def times(self, f, v):
        if not f.times:
            return 1
        name, add = f.times
        return add if name is None else v[name][0] + add

    def draw(self):
        v = {}
        for f in self.s.send:
            if not f.name:
                continue
            if f.times:
                v[f.name] = [self.rnd.getrandbits(f.bits) for _ in range(self.times(f, v))]
            elif f.value is not None:
                v[f.name] = [f.value]
            else:
                v[f.name] = [self.rnd.randint(f.low, f.high)]
        return v

    def answer(self, v):
        """what a device says to these values"""
        sent = {f.name: f for f in self.s.send if f.name}

        def term(t, f, i):
            if not isinstance(t, tuple):
                return t
            if t[0] == "field":
                x = v[t[1]]
                return x[i if sent[t[1]].times else 0]
            each = 2 if f.bits > 16 else 1
            place = total(t[1], f, 0) + i * each
            m = self.memory
            return m[place & 63] | m[place + 1 & 63] << 16 if each == 2 else m[place & 63]

        def total(expr, f, i):
            out = 0
            for op, t in expr:
                x = term(t, f, i)
                out = out + x if op == "+" else out - x if op == "-" else out ^ x
            return out

        return {f.name: [total(f.expr, f, i) & f.mask for i in range(self.times(f, v))]
                for f in self.s.reply if f.name}

    def words(self, fields, v):
        """value and bits of each word of a frame, a check over all before it"""
        out, c = [], self.s.check
        for f in fields:
            if f.name:
                out += [(x, f.bits) for x in v[f.name]]
            else:
                state = c.start()
                for x, n in out:
                    state = c.step(state, x, n)
                out.append((c.end(state), c.bits))
        return out

    # ---- bits and levels ----
    def bits(self, words):
        out = []
        for x, n in words:
            b = [x >> i & 1 for i in (range(n) if self.s.low_first else range(n - 1, -1, -1))]
            out += b
            if self.par is not None:
                out.append((sum(b) + self.par) & 1)
        return out

    def stuffed(self, bits):
        if not self.s.stuff:
            return bits
        most, kind = self.s.stuff
        out, run, last = [], 0, -1
        for b in bits:
            run, last = run + 1 if b == last else 1, b
            out.append(b)
            if run == most and (kind == "equal" or last == (kind == "ones")):
                run, last = 1, 1 - b
                out.append(last)
        return out

    def shapes(self, words):
        """levels of a frame and how many units each lasts"""
        s, rest = self.s, self.rest
        out = []
        if s.code == "uart":
            for x, n in words:
                for at in range(0, n, s.char):
                    low = at if s.low_first else n - s.char - at
                    c = [x >> low + i & 1 for i in range(s.char)]
                    c = c if s.low_first else c[::-1]
                    if self.par is not None:
                        c.append((sum(c) + self.par) & 1)
                    out += [(1 - rest, 1)] + [(rest if b else 1 - rest, 1) for b in c] + [(rest, s.stop)]
            return out
        all_ = self.stuffed(self.bits(words))
        if s.code == "pulse":
            if s.lead:
                out += [(1 - rest, s.lead[0]), (rest, s.lead[1])]
            for b in all_:
                out += [(1 - rest, s.pulse[2 * b]), (rest, s.pulse[2 * b + 1])]
            if s.stop:
                out.append((1 - rest, s.stop))
            return out
        level = rest
        for b in s.lead + all_:
            if s.code == "plain":
                out.append((b, 1))
            elif s.code == "flip":
                level ^= b == int(s.kind)
                out.append((level, 1))
            elif s.code == "manchester":
                first = b ^ (s.kind == "rise")
                out += [(first, 1), (1 - first, 1)]
            else:
                out.append((1 - level, 1))
                level = 1 - level if b != int(s.kind) else level
                out.append((level, 1))
        return out

    # ---- time ----
    def drive(self, at, wire, level):
        self.edges.append((at, wire, int(level)))

    def talk(self, at, wire, words, scale):
        """one frame, returns when it ends"""
        unit, now, pos, rnd = self.unit * scale, self.rest, at, self.rnd
        for level, units in self.shapes(words):
            if level != now:
                now = level
                self.drive(pos + 0.1 * unit * rnd.uniform(-1, 1), wire, now)
            pos += units * unit
        if now != self.rest:
            self.drive(pos + 0.1 * unit * rnd.uniform(-1, 1), wire, self.rest)
        return pos

    def clocked(self, at, out, answer, scale):
        s, rnd = self.s, self.rnd
        n, m = len(out), len(answer)
        first = n + s.after[0]
        whole = first + m if m else n
        t = self.bit * scale
        h, ck, early = t / 2, s.wires.index("clock"), s.kind == "first"
        if not s.select:
            at += t
        edge = [at + i * h + 0.1 * h * rnd.uniform(-1, 1) for i in range(2 * whole)]
        for i in range(whole):
            shift = edge[2 * i] if not early else edge[2 * i - 1] if i else at - h / 2
            if i < n:
                self.drive(shift + 0.1 * t * rnd.random(), self.data, out[i])
            if i == n and self.shared:
                self.drive(shift + 0.1 * t * rnd.random(), self.data, 1)
            if i >= first:
                self.drive(shift + 0.02 * t + 0.08 * t * rnd.random(), self.back, answer[i - first])
            self.drive(edge[2 * i], ck, 1 - self.rest)
            self.drive(edge[2 * i + 1], ck, self.rest)
        if m:
            self.drive(edge[-1] + 0.1 * t, self.back, 1)
        return edge[-1]

    def exchange(self, at, scale):
        s = self.s
        v = self.draw()
        a = self.answer(v) if s.reply else {}
        self.said.append((v, a))
        out = self.words(s.send, v)
        back = self.words(s.reply, a) if s.reply else []
        bit, other = self.bit * scale, 2 - scale
        if s.select:
            sel = s.wires.index("select")
            self.drive(at, sel, s.select[0])
            at += s.select[1] * bit
        if s.code == "clock":
            end = self.clocked(at, self.bits(out), self.bits(back), scale)
        else:
            end = self.talk(at, self.data, out, scale)
            if back:
                wait = s.after[0] + (s.after[1] - s.after[0]) * self.rnd.random()
                end = self.talk(end + wait * self.bit * other, self.back, back, other)
        if s.select:
            end += s.select[2] * bit
            self.drive(end, sel, not s.select[0])
        return end

    def pins(self):
        """each edge comes up to one clock early or late, as through real pins of our boards"""
        last = [0.0] * 4
        for k, (at, wire, level) in enumerate(self.edges):
            last[wire] = max(last[wire], at + self.rnd.choice((-1, 0, 1)))
            self.edges[k] = last[wire], wire, level
        self.edges.sort(key=lambda x: x[0])

    def all(self, exchanges=EXCHANGES):
        """one side is fast and one is slow, puts level changes in order of time"""
        rnd = self.rnd
        scale = self.scale = 1 + rnd.choice((-1, 1)) * self.s.error
        at = 1000.0
        self.ends = []
        while at < LEAST * CLK or len(self.ends) < exchanges and at < MOST * CLK:
            end = self.exchange(at, scale)
            self.ends.append((at, end))
            at = end + self.s.gap * self.bit * scale * (1 + rnd.random()) + 2
            if rnd.random() < 0.5:
                at += rnd.random() * LONGER * CLK
        self.edges.sort()
        if os.environ.get("PINS"):
            self.pins()


class Tape:
    """our chip with learn/ear.s, a word for each change, and it stops once 511 came since a last mark"""

    def __init__(self, changes, word, start):
        self.changes, self.next = changes, 0    # clock and levels of each change
        self.word, self.since = word, start
        self.words, self.mark, self.on = [], 0, False   # all words ever written, a memory holds 512 of these

    def put(self, clock, levels):
        dt = min(clock - self.since, 131071)
        self.words.append(f"{levels << 12 | (dt if dt < 2048 else 2048 | dt >> 6):04x}")
        self.since = clock

    def token(self, clock, pair):
        """a host sets a new mark, with a pair of words before it if time has to go on"""
        self.until(clock)
        if self.on and pair:
            self.put(clock, AWAY)
        if pair or not self.on:
            self.put(clock + 3, self.word)
        self.mark, self.on = len(self.words), True

    def until(self, clock):
        while self.next < len(self.changes) and self.changes[self.next][0] <= clock:
            t, self.word = self.changes[self.next]
            self.next += 1
            if self.on:
                self.put(max(t, self.since), self.word)
                if len(self.words) - self.mark == FULL:
                    self.put(t + 9, AWAY)
                    self.on = False

    def moves(self):
        """clock of a next change, so our model of a host need not look again and again before it"""
        return self.changes[self.next][0] if self.next < len(self.changes) else 1 << 60


def moves(side):
    """levels of four wires before a talk, then a clock and levels for each change"""
    level = list(side.idle) + [1] * (4 - len(side.idle))
    first = now = sum(b << i for i, b in enumerate(level))
    out = []
    for t, wire, v in side.edges:
        level[wire] = v
        word, at = sum(b << i for i, b in enumerate(level)), int(t) + 1
        if word != now:
            if out and out[-1][0] == at:
                out.pop()
            out.append((at, word))
        now = word
    return first, out


def span(side, seed):
    """clocks of a recording, it begins at some moment of a first exchange"""
    (start, end), rnd = side.ends[0], random.Random(f"{seed}/record")
    return int(start + rnd.random() * (end - start)), int(side.ends[-1][1]) + 2 * BEAT


def kept(unread, fast):
    """does a host get all words it has not read yet, if our tape goes on from here"""
    wait, each = TOKEN + 2 * STATUS, READ + STATUS / CHUNK
    return not unread or unread + (min(unread, CHUNK) * each + wait) * fast < FULL and (unread * each + wait) * fast < FULL - CHUNK


def record(side, seed):
    """words of a tape as a host reads these, each line starts in a pause and ends where a tape was full"""
    clock, last = span(side, seed)
    first, changes = moves(side)
    first = ([first] + [word for at, word in changes if at <= clock])[-1]
    tape = Tape([x for x in changes if x[0] > clock], first, clock)
    lines, fast = [], 0                 # and most changes in a clock so far

    def look():
        nonlocal clock
        clock += STATUS
        tape.until(clock)
        return len(tape.words)

    def token(pair):
        nonlocal clock
        clock += TOKEN
        tape.token(clock, pair)

    while clock < last:
        token(True)
        head = look()
        while clock < last:                     # wires have to rest between two looks
            before, head = head, look()
            if not tape.on:
                token(True)
            elif head == before:
                token(False)
                head = look()
                if head == before:
                    break
        line, new = [tape.words[head - 1]], []      # new words may turn out to be written over
        got = mark = head
        seen = quiet = clock
        while clock < last:
            if got == len(tape.words):          # an idle host looks again and again, which our model leaves out
                clock = max(clock, min(tape.moves() - STATUS, quiet + BEAT))
            before, head = head, look()
            fast = max(fast, (head - before) / (clock - seen))
            seen = clock
            if got - len(new) < head - 512:
                break
            line += new
            new, unread = [], head - got
            if not tape.on:                     # nothing on it gets lost any more
                if unread <= 512:
                    line += tape.words[got:-1]
                    clock += READ * unread + STATUS * (unread // CHUNK)
                break
            if head - mark > OFTEN:
                if head - mark + 3 * TOKEN * fast < FULL - 8:
                    if kept(unread, 1.1 * fast):
                        token(False)
                        mark = head
                elif not unread:                # our tape may stop before a mark gets there, so a new line starts in this pause
                    break
            if unread:
                new = tape.words[got:got + min(unread, CHUNK)]
                clock += READ * len(new)
                tape.until(clock)
                got, quiet = got + len(new), clock
            elif clock - quiet > BEAT:
                token(True)
                mark, quiet = got, clock
        else:
            line += new
        lines.append(" ".join(line))
    return lines


def heard(text, seed, exchanges=EXCHANGES):
    side = Side(text, seed)
    side.all(exchanges)
    return record(side, seed), side


def main():
    with open(sys.argv[1]) as f:
        lines, _ = heard(f.read(), sys.argv[2] if len(sys.argv) > 2 else 0)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
