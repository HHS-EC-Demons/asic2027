#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns a short description of a wire protocol into a program for our chip

usage describe.py sheet.txt controller|device [-o program.s]
docs/describe.md tells what each line of a description means
"""

import collections
import sys
from itertools import product
from math import ceil

import asm
from lines import KINDS, WINDOW, Limit, chunks
from sheet import Mistake, Sheet, flip, names_in

MEMORY = range(288, 512)        # words free for a program, pages of slots nobody uses
TAPE = 480                      # changes our tape holds, less a few
HOST = 260                      # clocks a host takes for a word once a queue is full
TURN = 36                       # fewest clocks between two turns it takes at our memory, formal/apart.sby proves this
ACTS = {"+": "add", "-": "sub", "^": "xor"}
EARLY, LAND = 2, 3              # a device with a clock leaves its tape one edge before its answer, or before a last bit of a request
TRIES = 0, 1, EARLY, LAND       # a simplest program comes first, then one which counts each clock


class Run:
    """a check on its way through a frame, a plain number until a first value enters"""

    def __init__(self, check, cell):
        self.check, self.cell = check, cell
        self.known = check.start() if check else 0
        self.dirty = False              # x holds more than memory


class Maker:
    """collects lines of a program, and `path`, its steps in time"""

    def __init__(self, sheet, role, turn=0.5, boost=False, ahead=12, helped=False, tight=0):
        self.s, self.role, self.turn, self.boost, self.ahead = sheet, role, turn, boost, ahead
        self.tight = tight              # above 0 for a protocol which a simpler program cannot play, see TRIES
        self.remain = ""                # loads an answer but for its first bit, which goes out while a device lands
        self.landed = False             # a device is back on pads before its request has ended
        self.helped = helped            # a second thread makes words of an answer
        self.made, self.extra, self.side = set(), [], []
        self.lines, self.path, self.have, self.labels = [], [], {}, 0
        self.cells, self.top, self.handler = {}, MEMORY.stop, None
        there = "back" if "back" in sheet.wires else "data"
        hear, talk = (there, "data") if role == "controller" else ("data", there)
        self.shared = bool(sheet.reply) and there == "data"
        self.code = KINDS[sheet.code](self, sheet, self.wired("tape", hear), self.wired("uio", talk))
        self.speed = self.code.speed()
        self.sent, self.todo = {}, []
        self.run = Run(sheet.check if any(not f.name for f in sheet.send) else None, "run")
        self.back = Run(sheet.check if any(not f.name for f in sheet.reply) else None, "back")
        self.pair = role == "device" and bool(self.run.check and self.back.check)
        self.both = False               # a loop steps both checks
        self.counted = False            # z holds a count for an answer

    # ---- lines ----
    def line(self, text, note=""):
        text = "        " + text
        self.lines.append(f"{text:<40}# {note}" if note else text)

    def op(self, *texts, note=""):
        for text in texts:
            self.line(text, note)
            self.path.append(("op", text.split()[0] in ("ld", "st", "push", "pull")))

    def wait(self, ops, first):
        """so many instructions, then an event due so many clocks after one before"""
        self.path += [("op", False)] * ops + ([("drive", first, first)] if first is not None else [])

    def hear(self, text, clocks, quiet=False, note=""):
        """a burst in tape time, which lasts so many clocks of a line, `quiet` is True if its levels stay, or how many changes come in a clock"""
        self.line(text, note)
        self.path.append(("hear", clocks, quiet))

    def drive(self, text, first, note="", clocks=0):
        """a burst in real time, due so many clocks after a last event, or None for any time"""
        self.line(text, note)
        self.path.append(("drive", first, max(clocks, first or 0)))

    def name(self, stem):
        self.labels += 1
        return f"{stem}{self.labels}"

    def label(self, name, note=""):
        self.lines.append(f"{name + ':':<40}# {note}" if note else f"{name}:")
        self.have = {}

    def set(self, reg, value, note=""):
        if self.have.get(reg) != value:
            self.op(f"mov {reg}, {value}", note=note)
            self.have[reg] = value

    def lose(self, *regs):
        for r in regs:
            self.have.pop(r, None)

    def setting(self, name, text):
        if self.have.get(name) != text:
            self.op(f"{name} {text}".rstrip())
            self.have[name] = text

    def mode(self, *flags):
        self.setting("mode", " ".join(f for f in flags if f))

    def broken(self, name):
        """a false claim or a missing edge goes on there"""
        self.op(f"mov h, {name}")
        self.handler = name

    def wire(self, **ends):
        self.setting("wire", " ".join(f"{k}={v}" for k, v in ends.items() if v))

    def wired(self, kind, role):
        return f"{kind}{self.s.wires.index(role)}"

    def must(self, reg, value):
        """a claim, a false one goes on at h"""
        if value < 8192:
            self.op(f"claim {reg} == {value}")
        else:
            self.op(f"xor q, {reg}, {value}", "claim q == 0")
            self.lose("q")

    def loop(self, f, body, first=None):
        """body for each word of a field, z counts down to 1, `first` stands for a first one"""
        done = self.name("done") if self.s.words(f)[0] == 0 or first else ""
        if self.s.words(f)[0] == 0:
            self.op(f"beq z, 0, {done}")
        if first:
            first()
            self.op(f"dec z, word{self.labels + 1}", f"jmp {done}")
        lines, labels, keep, outer, soon = len(self.lines), self.labels, dict(self.have), self.path, self.code.soon
        off = dict(self.code.off)
        while True:
            del self.lines[lines:]
            self.labels, self.have, self.path, self.code.soon, self.code.off = labels, dict(keep), [], soon, dict(off)
            top = self.name("word")
            self.lines.append(f"{top}:")
            body()
            self.op(f"dec z, {top}")
            lost = [k for k in keep if self.have.get(k) != keep[k]]
            if not lost:
                break
            for k in lost:
                del keep[k]
        self.path = outer + [("loop", f, self.path, bool(first))]
        if done:
            self.have = {k: v for k, v in self.have.items() if keep.get(k) == v}
            self.lines.append(f"{done}:")

    # ---- memory ----
    def cell(self, name, words=1):
        """address of a word, or of so many"""
        if name not in self.cells:
            self.top -= words
            if self.top < MEMORY.start:
                raise Limit("too long, words of one frame do not fit our memory")
            self.cells[name] = self.top
        return self.cells[name]

    def places(self, f, what, n):
        """where n words of a field live, one set for each time it comes"""
        if not f.times:
            return [f"[{self.cell((f, what, i))}]" for i in range(n)]
        most = self.s.words(f)[1]
        return [f"[z+{self.cell((f, what, i), most) - 1}]" for i in range(n)]

    def halves(self, f):
        return self.places(f, "value", 1 + (f.bits > 16))

    # ---- a field as numbers of up to 16 bits ----
    def pieces(self, f):
        """shift, data bits and parity of each number in order of time, parity covers a field or a character"""
        par, low = self.s.parity is not None, self.s.low_first
        if self.s.char:
            cuts = [(at, self.s.char, par) for at in range(0, f.bits, self.s.char)]
            return cuts if low else cuts[::-1]
        cuts = [(at, min(16, f.bits - at), False) for at in range(0, f.bits, 16)]
        cuts = cuts if low else cuts[::-1]
        if par and cuts[-1][1] < 16:
            cuts[-1] = (*cuts[-1][:2], True)
        elif par:
            cuts.append((0, 0, True))
        return cuts

    def length(self, fields):
        """most bits of a frame without its lead"""
        par = self.s.parity is not None
        return sum((f.bits + par) * (self.s.words(f)[1] if f.times else 1) for f in fields)

    def constant(self, f, piece):
        """a number of a constant field as io holds it"""
        at, n, par = piece
        v = f.value >> at & (1 << n) - 1
        if par:
            bit = (bin(v if self.s.char else f.value).count("1") + self.s.parity) & 1
            v = v | bit << n if self.s.low_first else v << 1 | bit
        return self.code.number(v, n + par)

    # ---- one word of a field comes in ----
    def word(self, f):
        """leaves it in y if it has up to 16 bits, and in memory"""
        cuts, where = self.pieces(f), self.halves(f)
        odd = f"[{self.cell('odd')}]"
        begun = set()
        for k, (at, n, par) in enumerate(cuts):
            last = k == len(cuts) - 1
            self.code.hear(n + par)
            if par and (self.s.char or len(cuts) == 1):
                self.op("par q, y, 0xffff", f"claim q == {self.s.parity}")
                self.lose("q")
            elif self.s.parity is not None and not self.s.char:
                if k:
                    self.op(f"ld q, {odd}", "xor q, y")
                    self.lose("q")
                if last:
                    self.op("par q, q, 0xffff", f"claim q == {self.s.parity}")
                else:
                    self.op(f"st {'q' if k else 'y'}, {odd}")
            if par and n:
                self.op(f"and y, {(1 << n) - 1}" if self.s.low_first else "shr y, 1")
            if len(cuts) == 1:
                if f.name and f.value is None:
                    self.op(f"st y, {where[0]}")
            elif n:
                self.gather(where, begun, at, n)
        if len(cuts) > 1 and f.bits <= 16:
            self.op(f"ld y, {where[0]}")

    def gather(self, where, begun, at, n):
        """n bits in y join a value in memory"""
        for half in {at // 16, (at + n - 1) // 16}:
            shift = at - 16 * half
            reg = "q" if shift else "y"
            if shift:
                self.op(f"shl q, y, {shift}" if shift > 0 else f"shr q, y, {-shift}")
            if half in begun:
                self.op(f"ld p, {where[half]}", f"or {reg}, p")
                self.lose("p")
            self.op(f"st {reg}, {where[half]}")
            begun.add(half)
            self.lose("q")

    # ---- checks, x holds one ----
    def enter(self, run):
        if self.have.get("x") is run and run.known is None:
            return
        self.spill()
        self.op(f"mov x, {run.known}" if run.known is not None else f"ld x, [{self.cell(run.cell)}]")
        run.known = None
        self.have["x"] = run

    def spill(self):
        other = self.have.get("x")
        if other and other.dirty:
            self.op(f"st x, [{self.cell(other.cell)}]")
            other.dirty = False

    def leave(self, run):
        """x goes to memory once another check needs x, or at once in a loop with both"""
        run.dirty = self.pair and not self.both
        if self.both:
            self.op(f"st x, [{self.cell(run.cell)}]")

    def before(self, run):
        """a loop needs a check in x, or in memory if two take turns there"""
        if not run.check or self.both and run.known is None and self.have.get("x") is not run:
            return
        self.enter(run)
        self.leave(run)

    def step(self, run, f, constant=False, fresh=False):
        """a value enters a check, it stands in y, or in memory above 16 bits"""
        check, where = run.check, self.halves(f)
        if not check:
            return
        if constant and run.known is not None:
            run.known = check.step(run.known, f.value, f.bits)
            return
        if constant and not fresh:
            for half, place in enumerate(where):
                self.op(f"mov y, {f.value >> 16 * half & 0xFFFF}", *([f"st y, {place}"] if f.bits > 16 else []))
        self.enter(run)
        if check.kind == "crc":
            parts = [(where[0], min(16, f.bits))] + ([(where[1], f.bits - 16)] if f.bits > 16 else [])
            for place, n in parts if check.refin else parts[::-1]:
                if f.bits > 16:
                    self.op(f"ld y, {place}")
                self.crc(check, n)
        else:
            for at in range(0, f.bits, check.bits):
                if at or f.bits > 16:
                    self.part(where, at, check.bits, f.bits)
                self.op(("add x, " if check.kind == "sum" else "xor x, ") + ("q" if at or f.bits > 16 else "y"))
        self.lose("q")
        self.leave(run)

    def part(self, where, at, n, bits):
        """q gets n bits of a value from `at` on, others may stand above, y may change if it has over 16 bits"""
        if bits <= 16:
            self.op(f"shr q, y, {at}" if at else "mov q, y")
            return
        half, shift = divmod(at, 16)
        self.op(f"ld q, {where[half]}", *([f"shr q, {shift}"] if shift else []))
        if half == 0 and shift + n > 16:
            self.op(f"ld y, {where[1]}", f"shl y, {16 - shift}", "or q, y")

    def crc(self, check, n):
        """n bits of y enter a crc in x, `crc` takes low bits first"""
        r = "y"
        if not check.refin:
            self.op(f"rev q, y, {n}")
            r = "q"
        at = 0
        while n - at >= 8:
            if at:
                self.op(f"shr q, {r}, 8")
                r = "q"
            self.op(f"crc {r}, 8")
            at += 8
        left = n - at
        if left and at:
            self.op(f"shr q, {r}, 8")
            r = "q"
        if left > 1 and check.bits + 8 - left <= 16:        # zeros first change nothing
            self.op(f"shl x, {8 - left}", f"shl q, {r}, {8 - left}", "crc q, 8")
            return
        for i in range(left):
            if i:
                self.op(f"shr q, {r}, 1")
                r = "q"
            self.op(f"crc {r}, 1")

    def total(self, run):
        """x gets a check as a frame holds it"""
        check = run.check
        if run.known is not None:
            self.spill()
            self.op(f"mov x, {check.end(run.known)}")
        else:
            self.enter(run)
            if check.kind == "crc" and not check.refout:
                self.op(f"rev x, x, {check.bits}")
            if check.negate:                # -x is ~x + 1
                self.op("xor x, 0xffff", "add x, 1")
            if check.xor:
                self.op(f"xor x, {check.xor}")
            if check.bits < 16 and (check.kind != "crc" or check.negate):
                self.op(f"and x, {check.mask}")
        self.lose("x")
        run.dirty = False

    # ---- a frame comes in ----
    def count(self, f):
        """z gets how often a field comes"""
        name, add = f.times
        c = next((g for g in self.s.send if g.name == name), None)
        if name is None or c.value is not None:
            self.op(f"mov z, {add + (c.value if c else 0)}")
        else:
            self.op(f"ld z, {self.halves(c)[0]}", *([f"add z, {add & 0xFFFF}"] if add else []))

    def take(self, fields, run):
        known, begun = set(), False
        for f in fields:
            if f.times:
                self.answer(known)
                also = self.beside(f, known)
                self.count(f)
                self.both = bool(also) and self.pair
                self.before(run)
                if also:
                    self.before(self.back)

                def body():
                    self.word(f)
                    self.step(run, f)
                    if also:
                        self.make(also, f)
                self.loop(f, body)
                self.both = False
            elif not f.name:                # all that can be done before a check comes is done by then
                self.total(run)
                self.count_ahead()
                whole = not (self.code.mixed_in or self.code.uneven or self.code.slow())     # a word comes in as one burst
                if self.tight and whole and (self.s.select or self.code.still()[0]):
                    self.match(f)       # what goes on after a wrong bit should not look like a rest
                else:
                    self.word(f)
                    self.op("xor x, y", "claim x == 0")
                self.lose("x")
            else:
                self.word(f)
                if f.value is None:
                    if f.high < f.mask:
                        self.op(f"claim y < {f.high + 1}")
                    if f.low:
                        self.op(f"claim y >= {f.low}")
                    self.step(run, f)
                else:
                    self.right(f)
                    self.step(run, f, constant=True, fresh=True)
            if not begun and (not f.times or self.s.words(f)[0] > 0):       # one which may come 0 times starts nothing
                self.code.settled()
                begun = True
            known.add(f.name)
            self.answer(known)

    def match(self, f):
        """a check in x is compared bit by bit as it comes in, so nothing is left to do after its last bit"""
        cuts, low = self.pieces(f), self.s.low_first
        self.op("mov y, x")
        for at, n, par in cuts:
            if self.tight == LAND and cuts[1:] == [(0, 0, True)] and lands(self):       # a last bit is a parity bit alone
                self.op("mov io, y")
                self.piece(f, None, *cuts[1])
                land(self, n, 0)
                return
            self.piece(f, None, at, n, par)
            if self.tight == LAND and (at, n, par) == cuts[-1] and lands(self):
                self.op("mov io, q" if low else "shr io, q, 1")
                land(self, n + par - 1, n + par - 1 if low else 0)
                return
            self.op(f"mov {self.code.held}, q")
            self.lose("p", "q")
            self.code.same(n + par)

    def count_ahead(self):
        """z for an answer, once nothing else needs z"""
        if self.role == "device" and not self.todo:
            self.ready(self.s.reply)
            self.counted = True

    def right(self, f):
        """a constant has to be right"""
        for half, place in enumerate(self.halves(f)):
            if f.bits > 16:
                self.op(f"ld y, {place}")
            self.must("y", f.value >> 16 * half & 0xFFFF)

    # ---- a frame goes out ----
    def build(self, f):
        """makes numbers to send from a value in y or in memory"""
        cuts, where = self.pieces(f), self.halves(f)
        out = []
        self.sent[f] = out
        for k, (at, n, par) in enumerate(cuts):
            if n and not par and at % 16 == 0 and not self.code.turned:
                if f.bits <= 16:
                    self.op(f"st y, {where[0]}")
                out.append(where[at // 16])
                continue
            self.piece(f, where, at, n, par)
            place = self.places(f, "sent", len(cuts))[k]
            self.op(f"st q, {place}")
            self.lose("p", "q")
            out.append(place)
        self.path.append(("made", f))

    def piece(self, f, where, at, n, par):
        """q gets one number to send, p is spare"""
        wide, low = f.bits > 16, self.s.low_first
        if par and not self.s.char:
            if wide:
                self.op(f"ld y, {where[0]}", f"ld q, {where[1]}", "xor y, q", "par p, y, 0xffff")
            else:
                self.op(f"par p, y, {f.mask}")
        if n:
            self.part(where, at, n, f.bits)
        if par:
            if n and low and f.bits > n:
                self.op(f"and q, {(1 << n) - 1}")
            if self.s.char:
                self.op(f"par p, q, {(1 << n) - 1}")
            if self.s.parity:
                self.op("xor p, 1")
            if not n:
                self.op("mov q, p")
            elif low:
                self.op(f"shl p, {n}", "or q, p")
            else:
                self.op("shl q, 1", "or q, p")
        if self.code.turned:
            self.op(f"xor q, {(1 << n + par) - 1}")

    def give(self, fields, due=0, rest=None):
        """fields of a frame go out, `due` is a time for its first number if it has one of its own

        `rest` loads all but a first bit of this number, if that bit is out"""
        if self.tight and self.code.chains:
            self.chain(fields)
            return

        def say(n, load, due):
            nonlocal rest
            if rest:
                n, load, rest = n - 1, rest, None
                if not n:
                    return
            self.code.say(n, load, *([due] if due != 0 else []))
        fields, held = list(fields), None
        while fields:
            f = fields.pop(0)
            cuts = self.pieces(f)
            if f.value is not None and not f.times:
                for c in cuts:
                    v = self.constant(f, c)
                    say(c[1] + c[2], lambda reg, v=v: self.op(f"mov {reg}, {v}"), due)
                    due = 0
                continue

            def body(due=0):
                self.path.append(("need", f))
                for c, place in zip(cuts, self.sent[f]):
                    take = "mov {}, y" if f is held else f"ld {{}}, {place}"
                    say(c[1] + c[2], lambda reg, take=take: self.op(take.format(reg)), due)
                    due = 0
            sizes = {n + par for _, n, par in cuts}
            if f.times and self.tight and self.code.flows and not rest and self.s.words(f)[0] and len(sizes) == 1:
                more = []               # fields right behind may belong to this stream too
                while fields and not fields[0].times and {n + par for _, n, par in self.pieces(fields[0])} == sizes:
                    more.append(fields.pop(0))
                if fields and not fields[0].times and fields[0].value is None and len(self.pieces(fields[0])) == 1:
                    held = fields[0]    # y holds this number before a stream ends
                self.flow(f, cuts, more, held, due)
            elif f.times:
                self.loop(f, body, (lambda: body(due)) if due != 0 or rest else None)
            else:
                body(due)
            due = 0

    def chain(self, fields):
        """fields of a code whose bits differ in length, where a next number is loaded while a last mark before it stands"""
        rows = []                       # for each number of a field its bits and what loads it
        for f in fields:
            cuts = self.pieces(f)
            texts = [f"ld y, {place}" for place in self.sent[f]] if f in self.sent else [f"mov y, {self.constant(f, c)}" for c in cuts]
            rows.append([(n + par, text) for (_, n, par), text in zip(cuts, texts)])

        def load(f, n, text):
            if f:                       # a first number of this field
                self.path.append(("need", f))
            self.op(text, *([f"mov x, {n - 1}"] if n > 1 else []))
        self.path.append(("left", self.code.space))
        ready = False                   # y holds a next number
        for i, (f, row) in enumerate(zip(fields, rows)):
            if not ready:
                load(f, *row[0])
            after = [(None, *number) for number in row[1:]]
            if f.times:                 # z counts down behind this
                n, text = row[0]
                base, _, at = text[:-1].rpartition("+")
                after.append((f, n, f"{base}+{int(at) - 1}]"))
                top, done, path = self.name("word"), self.name("done"), self.path
                if self.s.words(f)[0] == 0:
                    self.code.marks()           # a jump past all words skips this too
                    self.op(f"beq z, 0, {done}")
                self.path = []
                self.lines.append(f"{top}:")
            elif i + 1 < len(rows):
                after.append((fields[i + 1], *rows[i + 1][0]))
            else:
                after.append(None)
            for (n, _), then in zip(row, after):
                self.code.bits(n, lambda then=then: then and load(*then))
            ready = not f.times
            if f.times:
                self.op(f"dec z, {top}")
                self.path = path + [("loop", f, self.path, False)]
                self.lines.append(f"{done}:")
        self.lose("p", "q", "x", "y")

    def flow(self, f, cuts, more, held, due):
        """words of a field go out as one stream, so there is no time between two of these in which a next one has to be loaded"""
        n, code = cuts[0][1] + cuts[0][2], self.code
        words = [f"ld io, {place}" for place in self.sent[f]]
        top, on, last = self.name("word"), self.name("on"), ("drive", None, code.lasts(len(cuts) * n))
        self.path.append(("need", f))
        self.op(words[0])
        self.drive(f"do {n} stream {{ {code.out} }}", code.starts(due))
        for word in words[1:] + [f"jmp {on}"]:
            self.line(word)
        self.lines.append(f"{top}:")
        for word in words:
            self.line(word)
        self.lines.append(f"{on}:")
        self.line(f"dec z, {top}")
        self.path.append(("loop", f, [("need", f), last], True))        # a next word is loaded as soon as one before has begun
        for g in more:
            cuts = self.pieces(g)
            for c, place in zip(cuts, self.sent.get(g, cuts)):
                self.line(f"ld io, {place}" if g.value is None else f"mov io, {self.constant(g, c)}")
            self.path += [("need", g), last]
            last = "drive", None, code.lasts(len(cuts) * n)
        if held:
            self.line(f"ld y, {self.sent[held][0]}")
            self.lose("y")
            self.path.append(("need", held))
        self.path.append(last)
        self.op("sync")                 # takes a turn more once a stream has ended

    def ready(self, fields):
        """z counts words of a frame before it starts, so nothing but its bits takes time"""
        for f in fields:
            if f.times:
                self.count(f)

    # ---- what a device answers ----
    def needs(self, f):
        if not f.name or self.tight and f.value is not None and not f.times:    # a constant waits for nothing
            return set()
        return names_in(f.expr) | ({f.times[0]} - {None} if f.times else set())

    def answer(self, known):
        """makes each field of a reply once all it depends on is there"""
        while self.todo and self.needs(self.todo[0]) <= known:
            if self.helped and self.todo[0].times and all(self.needs(g) <= known for g in self.todo):
                self.apart(known)
                return
            f = self.todo.pop(0)
            if not f.name:
                self.total(self.back)
                self.op("mov y, x")
                self.build(f)
            elif f.times:
                for _, t in f.expr:
                    if isinstance(t, tuple) and t[0] == "memory":
                        self.value(t[1])
                        self.op("and y, 63", f"st y, [{self.cell('place')}]")
                self.count(f)
                self.before(self.back)
                self.loop(f, lambda: self.make(f))
            elif f.value is not None:
                self.step(self.back, f, constant=True)
            else:
                self.make(f)

    def apart(self, known):
        """a second thread makes all that is left of an answer, while this one listens on"""
        if self.have.get("x") is self.back:
            self.spill()
            self.lose("x")
        self.op("spawn maker")
        self.path.append(("spawn",))
        keep = self.lines, self.path, self.have
        self.lines, self.path, self.have, self.helped, self.made = [], [], {}, False, set(self.todo)
        self.label("maker", "a second thread makes words of an answer")
        self.op("mode")
        self.answer(known)
        self.op("halt")
        self.extra, self.side = self.lines, self.path
        self.lines, self.path, self.have = keep

    def beside(self, f, known):
        """a repeated field of a reply which can be made as each word of f comes in"""
        if self.todo and self.todo[0].times == f.times:
            g = self.todo[0]
            reads = any(isinstance(t, tuple) and t[0] == "memory" for _, t in g.expr)
            if self.needs(g) <= known | {f.name} and not reads:
                return self.todo.pop(0)
        return None

    def make(self, f, now=None):
        """one word of a reply, `now` is a request field whose word stands in y"""
        if f.bits > 16:
            where = self.halves(f)
            if any(op != "^" for op, _ in f.expr[1:]):
                raise Limit(f"our program adds numbers of up to 16 bits, and {f.name} has {f.bits}")
            for half in range(2):
                self.value(f.expr, None, half, f)
                if half and f.bits < 32:
                    self.op(f"and y, {(1 << f.bits - 16) - 1}")
                self.op(f"st y, {where[half]}")
        else:
            self.value(f.expr, now, 0, f)
            if f.bits < 16 and not self.exact(f):
                self.op(f"and y, {f.mask}")
        self.step(self.back, f)
        self.build(f)

    def exact(self, f):
        """a copy has no bits above its field"""
        if len(f.expr) > 1 or not isinstance(f.expr[0][1], tuple) or f.expr[0][1][0] == "memory":
            return False
        return next(g for g in self.s.send if g.name == f.expr[0][1][1]).bits <= f.bits

    def value(self, expr, now=None, half=0, f=None):
        """y gets 16 bits of a sum over fields of a request, numbers and memory"""
        for i, (op, term) in enumerate(expr):
            place, v = None, term
            if isinstance(term, tuple) and term[0] == "memory":
                if i:
                    raise Limit("our program reads memory first and adds to that, not before")
                self.recall(f, term, half)
                continue
            if isinstance(term, tuple):
                g = next(g for g in self.s.send if g.name == term[1])
                if g is now and i == 0 and g.bits <= 16:
                    continue
                v = g.value or 0
                if g.value is None:
                    where = self.halves(g)
                    place, v = where[half] if half < len(where) else None, 0
            v = v >> 16 * half & 0xFFFF
            if i == 0:
                self.op(f"ld y, {place}" if place else f"mov y, {v}")
            elif place:
                self.op(f"ld q, {place}", f"{ACTS[op]} y, q")
                self.lose("q")
            else:
                self.op(f"{ACTS[op]} y, {v}")

    def recall(self, f, term, half):
        """y gets a word of memory, a repeated field walks through it"""
        if f.times:
            place, spare = f"[{self.cell('place')}]", f"[{self.cell('spare')}]"
            self.op(f"st z, {spare}", f"ld z, {place}", "ld y, [z]", "add z, 1", "and z, 63",
                    f"st z, {place}", f"ld z, {spare}")
        elif half:
            self.op("add z, 1", "and z, 63", "ld y, [z]")
        else:
            self.value(term[1])
            self.op("and y, 63", "mov z, y", "ld y, [z]")

    # ---- a host ----
    def fetch(self):
        """values of a frame come from a host"""
        def one(f):
            for place in self.halves(f):
                self.op("pull y, 0", f"st y, {place}")
            self.step(self.run, f)
            self.build(f)
        for f in self.s.send:
            if not f.name:
                self.total(self.run)
                self.op("mov y, x")
                self.build(f)
            elif f.times:
                self.count(f)
                self.before(self.run)
                self.loop(f, lambda: one(f))
            elif f.value is None:
                one(f)
            else:
                self.step(self.run, f, constant=True)

    def tell(self, fields):
        """values of a frame go to a host"""
        def one(f):
            for place in self.halves(f):
                self.op(f"ld y, {place}", "push 1, y")
                self.path.append(("push",))
        free = [f for f in fields if f.name and (f.times or f.value is None)]
        for f in free:
            if f.times:
                self.count(f)
                self.loop(f, lambda: one(f))
            else:
                one(f)
        return bool(free)

    # ---- both roles ----
    def pause(self, clocks, act=""):
        """so many clocks of real time from last event"""
        n = ceil(clocks / WINDOW)
        self.set("p", max(2, round(clocks / n)))
        for k in chunks(n - 1):
            self.drive(f"do {k} {{ p: }}", self.have["p"])
        self.drive(f"do 1 {{ p: {act} }}", self.have["p"])

    def play(self, speed):
        """clocks our chip plays per clock while it catches up"""
        self.op("mark uio0", f"rewind {speed}")
        self.path.append(("speed", speed))

    def frame(self, fields):
        self.code.say_lead()
        self.code.say_body()
        self.give(fields)


def device(m):
    s, c = m.s, m.code
    m.todo = list(s.reply)
    m.play(m.speed)
    if m.speed > 1 or not s.reply:
        m.broken("hunt")
    else:                           # at speed 1 a program which fell behind stays behind, but answers in time
        m.broken("lost")
        m.label("lost", "after a false claim no answer is due, so there is time to reach real time")
        m.op("mark uio0", "rewind 8")
        m.mode()
        m.op(f"pin {m.wired('uio', 'data')}, off", *([] if m.boost else ["mark uio0", "rewind 1"]))
    m.label("hunt", "after a frame")
    if m.boost:
        m.play(8)
    gap = s.gap * c.t * (1 - s.error) - 0.5 * c.t
    if s.select:
        chip, high = m.wired("tape", "select"), s.select[0]
        m.op("guard off")
        if s.reply:                 # select may have cut an answer short, and then our chip still drives its wire
            m.op(f"pin {m.wired('uio', 'back' if 'back' in s.wires else 'data')}, off")
        m.wire(ck=chip)
        m.mode("inv_ck" if high else "", "tape")
        m.set("p", 4)
        m.hear("do 1 { high: ; fall: }", gap, quiet=True, note="select")
        m.op(f"guard {chip} {'low' if high else 'high'}", note="a frame ends with its select")
        left = s.select[1] * c.t
        if s.code != "clock":
            m.wire(**{"in": c.hear_on, "ck": c.hear_on})
            m.mode(*c.rx(*c.nrz(), want=c.low))
    else:
        inside = c.still()[0] * (1 + s.error)       # a rest longer than any within a frame
        least = (inside + s.gap) / 2 if 0 < inside < s.gap else 0.7 * s.gap
        if m.tight == LAND:         # a clock may have stopped within an answer
            m.op(f"pin {c.talk_on}, off")
        c.quiet(least)
        left = gap - least * c.t
    c.settle()
    if m.boost:
        m.play(m.speed)
    if c.first:
        m.hear(f"do 1 {{ {c.first}: }}", left, quiet=True)
    else:
        m.path.append(("rest", left))
    if s.code == "clock":
        m.wire(**{"in": c.hear_on, "ck": c.watch})
    c.lead(None)
    c.body()
    m.take(s.send, m.run)
    m.path.append(("asked",))
    if not m.landed:
        c.finish()
    if s.reply:
        reply(m)
        m.op("mode tape")           # nothing is missed while values go to a host
        m.have["mode"] = "tape"
    if not m.tell(s.send):
        m.op("push 1, zero")
    m.op("jmp hunt")
    m.lines += m.extra


def lands(m):
    """whether a device can be back on pads before a last bit of a request, and an answer right behind it needs its first word"""
    f = m.s.reply[0] if m.role == "device" and m.s.code == "clock" and m.s.reply else None
    return f and m.counted and (m.s.after[0] > 0 or f not in m.made and (not f.times or m.s.words(f)[0] > 0))


def land(m, n, place):
    """n bits of a request have to be as in io, and a last one as in q at this place, before which a device goes back to pads

    so nothing is left to do after that bit but to load an answer, and if this starts at once its first bit goes out
    within that same burst, so each level of both bits has lines of its own"""
    s, c, low = m.s, m.code, m.s.low_first
    f, now, on = s.reply[0], not s.after[0], m.name("on")
    cut = m.pieces(f)[0]
    top, known = 0 if low else cut[1] + cut[2] - 1, f.value is not None and not f.times

    def each(reg, bit, then):
        one, path, have = m.name("one"), m.path, m.have
        m.op(f"bset {reg}, {bit}, {one}")
        path = list(m.path)
        for level in (0, 1):
            m.path, m.have = list(path), dict(have)
            if level:
                m.lines.append(f"{one}:")
            then(level)

    def last(act):
        def bits(level):
            m.set("p", c.hold)
            c.same(n)
            m.wire(**{"in": m.wired("uio", "data"), "ck": m.wired("uio", "clock"), "out": c.talk_on})
            m.mode(*c.tx(), "" if s.select else "limit")
            m.drive(f"do 1 {{ {c.take}: is{level} ; {c.shift}: {act} }}", c.soonest(2))
            m.op(f"jmp {on}")
        each("q", place, bits)

    m.lose("p", "q")
    if not now:
        last("")
    elif known:
        v = m.constant(f, cut)
        m.remain = f"mov io, {v >> 1 if low else v}"
        last(f"d{v >> top & 1}")
    else:
        m.remain = f"ld io, {m.sent[f][0]}"
        m.op(f"ld p, {m.sent[f][0]}")
        if low:
            m.remain = f"ld io, [{m.cell('rest')}]"
            m.op("shr y, p, 1", f"st y, [{m.cell('rest')}]")
        each("p", top, lambda level: last(f"d{level}"))
    m.lines.append(f"{on}:")
    m.landed = True


def reply(m):
    """a device answers"""
    s, c = m.s, m.code
    if not m.counted:
        m.ready(s.reply)
    a, b = s.after
    if s.code == "clock":
        hold = c.hold if m.tight else max(2, c.T // 4)
        if m.landed:                # one edge has passed
            for k in chunks(max(a - 1, 0)):
                m.drive(f"do {k} {{ {c.shift}: }}", c.soonest(2), clocks=c.soonest(2 * k))
        else:
            if a:
                m.set("p", hold)
            late = 1                # a first of these edges comes after half a clock
            early = m.tight == EARLY    # a last one comes on a pad, and wires change before
            for k in chunks(a - early):
                m.hear(f"do {k} {{ {c.shift}: }}", c.soonest(2 * k - late),
                       quiet=m.tight and (2 * k + 1) / (k * c.t))       # only a clock runs on, and data may go back to rest
                late = 0
            m.wire(ck=m.wired("uio", "clock"), out=c.talk_on)
            m.mode(*c.tx())
            if early:
                m.drive(f"do 1 {{ {c.shift}: }}", c.soonest(2))
        m.give(s.reply, due=c.soonest(2 if a else 1) if not m.remain else 0, rest=m.remain and (lambda reg: m.op(m.remain)))
        m.set("p", hold)
        if m.tight:                 # a master takes this bit half a clock later, and a wire is free before a next one
            m.drive("do 1 { p: dz }", hold)
        else:
            m.drive(f"do 1 {{ {c.take}: ; p: dz }}", c.soonest(1))
        return
    if m.boost:
        m.play(8)
    # a level takes 3 clocks to reach us on tape, ours takes 1 to reach a pad, and time stands
    # still for 8 more while our program leaves its tape
    loose = 0.1 + s.error * (c.still()[1] + 1) + 2 / c.t    # bits by which an end of a request looks late to us
    aim = a + m.turn * (b - a)
    if a < b:
        aim = max(a, min(aim, b + 0.25 - loose))
    total = c.tail + aim * c.t - 12
    ahead = c.lead_in() + m.ahead
    left = total - ahead
    if left < 2:
        raise Limit(f"too fast, an answer is due {total:.0f} clocks after a last sample and our program needs {ahead + 2}")
    n = ceil(left / WINDOW)
    m.set("p", round(left / n))
    for k in chunks(n):
        m.hear(f"do {k} {{ p: {c.rest} }}", left * k / n, quiet=True)
    c.begin(ahead, drive=total - c.tail - c.ahead > c.t)
    m.frame(s.reply)
    c.end(True)


def controller(m):
    s, c = m.s, m.code
    if s.code == "clock":
        clocked(m)
        return
    if s.select:
        m.wire(out=m.wired("uio", "select"))
        m.drive(f"do 1 {{ now: {'d0' if s.select[0] else 'd1'} }}", None)
    m.wire(out=c.talk_on)
    m.drive(f"do 1 {{ now: {c.rest} }}", None)
    m.label("next", "a host gives values of one frame")
    m.fetch()
    if s.reply:
        m.label("rest", "a line rests so long before a frame")
        m.broken("rest")
        c.quiet(s.gap + c.still()[1] + 0.5, live=True)
        m.path.append(("free",))
    else:
        m.mode()
        m.path.append(("free",))
        m.pause(s.gap * c.t + 30)
    m.ready(s.send)
    m.mode()
    if s.select:
        high, lead, lag = s.select
        m.wire(out=m.wired("uio", "select"))
        m.drive(f"do 1 {{ now: {'d1' if high else 'd0'} }}", None)
        c.begin(max(round(lead * c.t), c.lead_in() + 40))
    else:
        m.drive("do 1 { now: }", None)
        c.begin(c.lead_in() + 40)
    m.frame(s.send)
    off = c.end(m.shared, bool(m.tight))
    if s.reply:
        hear_reply(m, off)
    else:
        if off < 0:
            m.pause(-off)
        m.op("push 1, zero")
    m.label("over")
    if s.select:
        m.mode()
        m.wire(out=m.wired("uio", "select"))
        m.pause((lag + 1) * c.t + 20, "d0" if high else "d1")
    m.op("jmp next")


def clocked(m):
    """a controller which drives a clock, one thread for bits and one for clock and select"""
    s, c = m.s, m.code
    m.op("spawn clock")
    m.label("next", "a host gives values of one frame")
    m.fetch()
    pulses(m)
    m.wire(ck=m.wired("uio", "clock"), out=c.talk_on)
    m.mode(*c.tx())
    m.ready(s.send)
    m.op("push 4, y", note="our clock starts")
    m.path.append(("free",))
    m.give(s.send, due=None)
    if s.reply:
        leave = "dz" if m.shared else c.rest
        m.drive(f"do 1 {{ {c.shift}: {leave} ; {c.take}: }}" if s.after[0] else f"do 1 {{ {c.take}: }}",
                c.T if s.after[0] else c.T // 2)
        hear_reply(m, 0)
    else:
        m.drive(f"do 1 {{ {c.take}: }}", c.T // 2)
        m.op("push 1, zero")
    m.label("over", "our clock has stopped")
    m.op("pull y, 5", "jmp next")
    clock(m)


def pulses(m):
    """y gets how many clocks an exchange takes"""
    s = m.s
    fixed, each, count = s.after[0], 0, ""
    for f in s.send + s.reply:
        n = f.bits + (s.parity is not None)
        name, add = f.times or (None, 1)
        c = next((g for g in s.send if g.name == name), None)
        fixed += n * (add + (c.value or 0 if c else 0))
        if c and c.value is None:
            each += n
            count = m.halves(c)[0]
    if each:
        m.op(f"ld x, {count}")
    m.op(f"mov y, {fixed & 0xFFFF}")
    for k in range(each.bit_length()):
        if each >> k & 1:
            m.op(*([f"shl q, x, {k}", "add y, q"] if k else ["add y, x"]))
    m.lose("x", "q")


def clock(m):
    """a thread of its own drives clock and select"""
    s, c = m.s, m.code
    if c.T < 14:
        raise Limit(f"too fast, a clock lasts {c.T} clocks of our chip and our program needs 14")
    first, second = ("c0", "c1") if s.rest else ("c1", "c0")
    high, lead, lag = s.select or (False, 1, 1)
    on, off = ("d1", "d0") if high else ("d0", "d1")
    m.label("clock", "a thread of its own")
    m.wire(ck=m.wired("uio", "clock"), out=m.wired("uio", "select") if s.select else "")
    m.mode()
    m.drive(f"do 1 {{ now: {off} {second} }}", None)
    m.label("ticks")
    m.op("pull y, 4", note="clocks of one exchange")
    m.drive(f"do 1 {{ now: {on} }}", None)
    m.pause(max(lead * c.t, 40))
    m.set("p", c.T - c.T // 2)
    m.set("q", c.T // 2)
    m.op("mov io, zero")
    m.drive(f"do 1 stream now {{ p: {first} {'putn' if high else 'put'} ; q: {second} }}", None, note="put keeps select")
    m.lines.append("more:")
    m.op("dec y, feed", "sync")
    m.pause(max(lag * c.t, 20), off)
    m.pause(s.gap * c.t)
    m.op("push 5, zero", "jmp ticks")
    m.lines.append("feed:")
    m.op("mov io, zero", note="one word is one clock")
    m.op("jmp more")


def hear_reply(m, off):
    """a controller gets an answer, `off` tells how far its last event stands behind a last bit"""
    s, c = m.s, m.code
    a, b = s.after
    if not c.marked:
        m.op("mark uio0")           # play starts anew from here
    m.path.append(("turn", c.T if s.code == "clock" else (a * (1 - s.error) - 0.25) * c.t - off))
    play = [f"rewind {m.speed}", "mode tape"]
    m.op(*(play[::-1] if c.marked else play))       # no time goes by on tape before we listen
    m.have["mode"] = "tape"
    if s.code == "clock":
        m.broken("broken")
        m.wire(**{"in": c.hear_on, "ck": c.watch})
        c.lead(None)
        for k in chunks(max(a - 1, 0)):
            m.hear(f"do {k} {{ {c.take}: }}", k * c.t)
    else:
        window = (b / (1 - s.error) + 1) * c.t + c.late - off       # a device counts b bits by its own clock
        n = ceil(window / WINDOW)
        m.wire(**{"in": c.hear_on, "ck": c.hear_on})
        m.mode(*c.rx(*c.nrz(), want=c.low))
        c.settle()
        if n > 1:
            m.op(f"mov z, {n}")
            m.broken("again")
        else:
            m.broken("none")
        m.mode(*c.rx(*c.nrz(), "limit", want=c.low))
        m.set("q", round(window / n))
        m.lines.append("wait:")
        if not c.first:             # looks once more from here, now for bits
            m.op("mark uio0")
        m.hear(f"do 1 {{ {c.first or 'fall'}: }}", max(0, a * c.t - off) + c.late, quiet=True)
        m.broken("broken")
        if not c.first:
            m.op(f"rewind {m.speed}")
            m.hear("do 1 { now: }", 1)
        c.lead(min(round(window / n) + 1000, 65000))
        c.body()
    m.take(s.reply, m.back)
    c.finish()
    if s.select and c.tail > c.t:       # a frame ends well after its last sample
        parts = ceil(c.tail / WINDOW)
        m.set("p", round(c.tail / parts))
        m.hear(f"do {parts} {{ p: }}", c.tail)
    m.mode()                        # a slow host stops no time on tape
    m.op("push 1, zero", note="a good answer, its values follow")
    m.path.append(("push",))
    m.tell(s.reply)
    m.op("jmp over")
    m.path.append(("end",))
    if s.code != "clock":
        if n > 1:
            m.label("again")
            m.op("dec z, wait")
        m.label("none", "no answer")
        m.op("mov y, 2", "push 1, y", "jmp over")
    m.label("broken", "a broken answer")
    m.op("mov y, 1", "push 1, y")


# ---- time ----
def making(m, count):
    """instructions a second thread has run once each word of an answer is made, and how many it runs in all"""
    made, ops = collections.defaultdict(list), 0

    def walk(steps):
        nonlocal ops
        for step in steps:
            if step[0] == "op":
                ops += 1
            elif step[0] == "made":
                made[step[1]].append(ops)
            elif step[0] == "loop":
                for _ in range(m.s.words(step[1], count) - step[3]):
                    walk(step[2])
    walk(m.side)
    return made, ops


def delays(m, count):
    """delays of each bit of a frame, heard and said"""
    ways = {"in": [], "out": []}

    def walk(steps):
        for step in steps:
            if step[0] == "bits":
                ways[step[1]] += step[2]
            elif step[0] == "loop":
                for _ in range(m.s.words(step[1], count) - step[3]):
                    walk(step[2])
    walk(m.path)
    return ways["in"], ways["out"]


def timing(m, counts):
    """walks steps of frames with these counts in a row, raises Limit where our program comes late"""
    s, dense = m.s, m.code.density
    now = {"behind": 0.0, "queue": 0, "worst": 0.0, "speed": m.speed, "line": 0.0, "start": 0.0,
           "spawned": None, "job": 0, "bursts": 0}
    made, took, count, left = {}, 0, 0, None

    def begin(late=0.0):
        """instructions from here on, turns a host may take at our memory, and an instruction which may meet a next one"""
        now.update(late=late, ops=0, turns=0, free=0)

    def side(ops):
        """clocks a second thread takes at most, as each burst of ours may cost it one, and each turn of a host"""
        clocks = 3 * ops + now["bursts"] + 1
        return clocks + (clocks + TURN) // (TURN - 1)

    def spent():
        """clocks since a last event, and how many of these went to a host or to another thread of ours"""
        ops, waits = now["ops"], now["turns"]
        if now["spawned"] is not None and now["line"] < now["spawned"] + side(now["job"]):
            waits = 2 + 3 * ops // TURN     # both threads may want one clock, and a turn may meet either
        elif m.role == "controller" and s.code == "clock":
            waits += 1 + 3 * (ops + waits + 3) // m.code.T      # a thread for our clock runs 3 instructions in each period
        waits += now["late"]
        clocks = now["behind"] + 5 + 3 * ops + waits
        now["bursts"] += 1
        begin()
        return clocks, waits

    def walk(steps):
        nonlocal left
        for step in steps:
            kind = step[0]
            if kind == "op":
                if step[1] and now["ops"] >= now["free"]:
                    now["turns"] += 1
                    now["free"] = now["ops"] + ceil((TURN - 1) / 3)     # a turn costs a clock, and an instruction takes 3
                now["ops"] += 1
            elif kind == "loop":
                for _ in range(s.words(step[1], count) - step[3]):
                    if walk(step[2]):
                        return True
            elif kind == "speed":
                now["speed"] = step[1]
            elif kind == "push":
                now["queue"] += 1
                if now["queue"] > 16:
                    now["behind"] += HOST
            elif kind == "spawn":           # a thread rests for 10 clocks, and a new one starts after up to 26
                now["spawned"] = now["line"] + now["behind"] + 5 + 3 * now["ops"] + now["turns"] + 26
                now["ops"] += 3
                now["job"], now["bursts"] = took, 0
            elif kind == "asked":
                if took and side(took) > now["line"] - now["start"]:
                    raise Limit(f"too fast, an answer takes {side(took)} clocks to make and a next request may come sooner")
            elif kind == "need" and len(made[step[1]]) > now.get(step[1], 0):
                due = now["spawned"] + side(made[step[1]][now[step[1]]])
                now[step[1]] += 1
                if due > now["line"]:
                    raise Limit(f"too fast, a word of an answer is due {due - now['line']:.0f} clocks before it is made")
            elif kind in ("hear", "rest"):
                clocks = spent()[0] if kind == "hear" else now["behind"]
                now["line"] += step[1] * (1 - s.error)
                now["worst"] = max(now["worst"], clocks)
                share = 1 / now["speed"]
                if kind == "hear" and step[2] is not True:      # each change takes time of its own
                    share += (3 if now["speed"] > 1 else 2) * (step[2] or dense)
                now["behind"] = max(0.0, clocks - step[1] * (1 - s.error) * (1 - share))
            elif kind == "left":            # a next event is due so many clocks after one before
                left = step[1]
            elif kind == "drive" or kind == "turn":
                (clocks, waits), due = spent(), left if step[1] == "left" else step[1]
                if due is not None and clocks - min(waits, m.code.spare) > due:
                    what = "an answer may come" if kind == "turn" else "a next bit is due"
                    raise Limit(f"too fast, {what} {due:.0f} clocks after one before and our program needs {clocks:.0f}")
                now["behind"] = 0.0
                if kind == "drive":
                    now["line"] += step[2]
                    if due is not None:         # a level which begins late still ends on time
                        begin(max(0.0, clocks - max(due, step[2])))
            elif kind == "leave":           # what our program is behind would shift all that follows
                if now["behind"] > 1:
                    raise Limit(f"too fast, our program is {now['behind']:.0f} clocks behind when an answer is due")
                begin()
            elif kind == "free":
                now["behind"] = 0.0
                begin()
            elif kind == "end":
                return True
        return False

    begin()
    ends = []
    for count in counts:
        made, took = making(m, count)
        now["queue"], now["start"] = 0, now["line"]
        now.update(dict.fromkeys(m.made, 0))
        walk(m.path)
        ends.append(now["behind"])
    if counts[-1] == counts[-2] and ends[-1] > ends[-2] + 1:
        raise Limit(f"too fast, our program falls {ends[-1] - ends[-2]:.0f} clocks further behind with each frame")
    if now["worst"] * dense > TAPE:
        raise Limit(f"too long, our program falls {now['worst']:.0f} clocks behind and our tape holds {TAPE} level changes")
    return now["worst"]


def write(text, role, tries=TRIES):
    """returns a program for one role and polynomials for a host to load, a tight one only if no simpler one will do"""
    s = Sheet(text)
    if role not in ("controller", "device"):
        raise Mistake(f"role {role} is unknown, use controller or device")
    why = None
    device_only = role == "device" and s.reply
    room = s.after[1] - s.after[0] if device_only else 0
    turns = (0.5, 0.8, 1 - 0.25 / room, 1 - 0.1 / room, 1.0) if room else (0.5,)        # an edge strays by 0.1 bits
    helps = (False, True) if device_only and any(f.times for f in s.reply) else (False,)
    early = device_only and s.code == "clock" and s.after[0] > 1
    for tight, helped, boost, turn, ahead in product([k for k in tries if k != EARLY or early], helps, (False, True), turns,
                                                     (12, 20, 30) if device_only else (12,)):
        try:
            m = Maker(s, role, turn, boost, ahead, helped, tight)
            if boost and m.speed == 8:
                continue
            (controller if role == "controller" else device)(m)
            if helped and not m.side or tight == LAND and not m.landed:
                continue
            most = max(s.counts())
            for count in s.counts():
                if m.code.mixed_in or m.code.mixed_out:
                    m.code.check(*delays(m, count))
                timing(m, [count] * 4)
                if count < most:            # a short frame leaves less time to catch up after long ones
                    timing(m, [most] * 3 + [count])
            prog = asm.assemble("\n".join(m.lines))
        except Limit as e:
            why = why or e
        except asm.AsmError as e:
            if "512" not in str(e):
                raise
            why = why or Limit(f"too long, {e}")
            if not tight:
                raise why from None
        else:
            poly = flip(s.check.poly, s.check.bits) if s.check and s.check.kind == "crc" else 0
            return "\n".join(m.lines) + "\n", prog, poly
    raise why


def main():
    if len(sys.argv) < 3:
        sys.exit("write describe.py sheet.txt controller|device [-o program.s]")
    try:
        with open(sys.argv[1]) as f:
            text, prog, poly = write(f.read(), sys.argv[2])
    except (OSError, Mistake, Limit) as e:
        sys.exit(f"{sys.argv[1]} gives no program, {e}")
    if "-o" in sys.argv:
        with open(sys.argv[sys.argv.index("-o") + 1], "w") as f:
            f.write(text)
        print(f"{len(prog.code)} of 512 words, polynomial 0 is {poly:#x}")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
