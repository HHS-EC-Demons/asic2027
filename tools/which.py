#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""writes a program which names one of several protocols on unknown wires, then tells all words since a first edge

usage which.py one.txt two.txt ... [-o program.s]
docs/describe.md tells what each line of a description means
"""

import re
import sys
from functools import cached_property
from itertools import cycle, product
from math import ceil

import asm
from describe import Maker
from lines import LONGEST, Limit, Line, chunks, pack
from sheet import Mistake, Sheet, flip

SURE = 24               # bits which have to be right before a guess counts
MOST = 4                # frames a guess may take for that
HELD = 480              # changes of wires until a name, our tape holds 511 and time goes on
SILENCE = 131000        # clocks without a change which a replay shows
GUESSES = 13            # one more copy keeps time
OWN = 13                # words of memory for values of a guess

COMMON = """
# names one of {count} protocols on uio0 to uio3, then tells all words since a first edge
# queue 1 gets 0xffff if all wires rested as between two frames, then a number from 1 and words of each frame,
# or 0 if none of these fits, and a next try follows
.equ PLACES 1           # where a guess starts, 1 frame less than it needs from bit 9 on, wires which may move
                        # first from bit 11 on, and bit 15 if tape holds all until a name
.equ POLYS {polys}
.word PLACES {places}
.word POLYS {values}
again:  mark uio0
search: rewind 8
        mode tape limit
        mov y, {windows}                # wires rest so many windows between frames
        mov h, calm
        mov q, {window}
        do 1 {{ now: }}
        jal z, look
busy:   do 16 {{ edge: }}                 # a copy whose wire rests ends, a last one goes on
        jmp busy
more:   do 1 {{ now: ; edge: }}
        jmp again
calm:   dec y, more
start:  mark uio0                       # all wires rest
        mov h, start
        do 1 {{ now: }}
        jal z, look
        do 1 {{ edge: }}                  # a first wire moves
        cut
        sub y, 1                        # y was 0
        push 1, y
        rewind {speed}
        mode tape
        do 1 {{ now: }}
        add y, x, 7
        fork {copies}
        add x, 1
        st x, [my+13]
        ld z, [my+13]
        ld p, [z+PLACES-1]
        shr q, p, y                     # another wire moves first in this protocol
        and q, 1
        claim q == 1
        ld y, [z+POLYS-1]
        st y, [my+14]
        shr q, p, 9
        and q, 3
        add q, 1
        st q, [my+15]
        jr p
look:   fork 4                          # one copy looks at each wire, x says which
        add x, 20
        shl p, x, 5
        or pins, x, p
        jr z
keep:   mov z, {slices}                 # a copy which keeps time
        mov p, {slice}
tick:   do 1 {{ p: }}
        mov y, stat
        bset y, 4, none                 # every guess was false
        dec z, tick
none:   cut
        push 1, zero
        mov h, again                    # if tape lost a first edge
        jmp search                      # a next pause comes after a first edge, so not much later
found:  ld p, [my+15]                   # a frame is right
        bge p, 8, on
        dec p, later
        cut                             # and that is enough
        mov h, q
        ld z, [my+13]
        push 1, z
        st q, [my+13]
        mov p, 255                      # from now on this guess tells its words
        st p, [my+15]
        ld p, [z+PLACES-1]
        bclr p, 15, on
        guard off
        rewind {speed}
        jr p
later:  st p, [my+15]
on:     jr q
next:   ld p, [my+15]                   # a guess with a name looks for a next frame
        blt p, 8, go
wait:   mark uio0                       # and marks anew from time to time, since silence takes time to play
        rewind 2
        mode tape limit
        mov h, wait
        mov q, {silence}
        do 1 {{ now: ; edge: }}
        rewind {speed}
        ld h, [my+13]
go:     jr z
tell:   ld p, [my+15]                   # y goes to a host once a guess has a name
        blt p, 8, still
        push 1, y
still:  jr q
steps:  ld y, [my+14]                   # p bits enter a crc in x
bit:    bclr x, 0, zeros
        shr x, 1
        xor x, y
        dec p, bit
        jr q
zeros:  shr x, 1
        dec p, bit
        jr q
"""


def certain(s, fields):
    """bits of a frame which have to be right, those alike in each frame and those which change"""
    lead = 0
    if s.lead and s.code != "pulse":        # a regular start of a lead tells little
        step = 1 if s.code in ("plain", "manchester") else 0
        regular = next((i for i in range(1, len(s.lead)) if s.lead[i] != s.lead[i - 1] ^ step), len(s.lead))
        lead = min(regular - 1, 2) + len(s.lead) - regular
    alike, change = lead, 0
    for f in fields:
        times = s.words(f)[0] if f.times else 1
        if not f.name:
            change += f.bits
        elif f.value is not None:
            alike += f.bits
        if s.parity is not None:
            change += times * (f.bits // s.char if s.char else 1)
    return alike, change


def dull(s, frames, first, turn):
    """a last word if these frames may come from a wire at rest or an even wave, else None"""
    if s.stuff and not turn and s.stuff[1] in ("equal", ("zeros", "ones")[first]):
        return None
    seen, value = {}, None
    for fields in frames:
        wave, state = cycle((first, first ^ turn)), s.check.start() if s.check else 0
        for f in fields:
            name, add = f.times or (None, 1)
            for _ in range(seen.get(name, 0) + add):
                bits = []
                for _ in range(f.bits // (s.char or f.bits)):
                    start = [next(wave) for _ in range(1 if s.char else 0)]
                    part = [next(wave) for _ in range(s.char or f.bits)]
                    odd = [next(wave) for _ in range(0 if s.parity is None else 1)]
                    stop = [next(wave) for _ in range(s.stop if s.char else 0)]
                    if any(start) or not all(stop) or odd and sum(part + odd) % 2 != s.parity:
                        return None
                    bits += part
                value = pack(bits, s.low_first)
                wanted = s.check.end(state) if not f.name else f.value
                if wanted not in (None, value) or not f.low <= value <= f.high:
                    return None
                seen[f.name] = value
                if s.check:
                    state = s.check.step(state, value, f.bits)
    return value


class Guess(Maker):
    """hears frames as a device does, and answers on that same wire, a claim which fails ends it"""

    def __init__(self, text, tag, slot=None):
        self.text, self.tag, self.slot = text, tag, slot
        s = Sheet(text)
        self.heard = s.send + (s.reply if s.reply and "back" not in s.wires else [])
        sure = [certain(s, s.send)] + ([certain(s, s.reply)] if self.heard != s.send else [])
        alike, change = sum(a for a, _ in sure), sum(c for _, c in sure)
        self.frames = 1 if alike + change >= SURE else ceil((SURE - alike) / change) if change else MOST + 1
        if self.frames > MOST:
            raise Limit(f"a frame holds {alike + change} bits which have to be right, too few for a name")
        super().__init__(s, "device")
        if self.speed < 4:
            raise Limit(f"too fast, a guess has to catch up at 4 clocks per clock, and this one stands {self.speed}")
        self.pair = False
        c = self.code
        c.uneven = False
        pause = getattr(c, "pause", 1.5 * c.t if s.code == "clock" and not s.select else 0)
        if s.pulse and s.lead:
            pause += 0.5 * s.lead[1] * c.t
        self.slow = pause > LONGEST             # no delay lasts so long, so an edge which never comes ends no guess
        if self.slow:
            c.settled = lambda: None
            if s.code == "clock":
                c.hear = lambda n: Line.hear(c, n)
        if self.rest[0] > self.rest[1]:
            raise Limit("a level within a frame lasts as long as a pause between two, so a start is hard to find")
        self.poly = flip(s.check.poly, s.check.bits) if s.check and s.check.kind == "crc" else 0
        self.write()
        if slot is None and self.size > ROOM:
            raise Limit(f"a guess takes {self.size} words, and {ROOM} are free")

    def name(self, stem):
        self.labels += 1
        return f"{stem}_{self.tag}_{self.labels}"

    def cell(self, name, words=1):
        if name not in self.cells:
            free = [k for k in range(OWN) if f"my+{k}" not in self.cells.values()]
            if not free:
                raise Limit(f"a guess has {OWN} words of its own, too few")
            self.cells[name] = f"my+{free[0]}"
        return self.cells[name]

    def places(self, f, what, n):
        return [f"[{self.cell((f, what, i))}]" for i in range(n)]

    def count_ahead(self):
        """a guess sends no answer"""

    def word(self, f):
        super().word(f)
        if f.name and f.value is None:
            for place in self.halves(f) if f.bits > 16 else [None]:
                if place:
                    self.op(f"ld y, {place}")
                self.op("jal q, tell")
            self.lose("p", "q")

    def crc(self, check, n):
        """n bits of y enter a crc in x, our chip steps two polynomials and a program all others"""
        if self.slot is not None:
            at = len(self.lines)
            super().crc(check, n)
            if self.slot:
                self.lines[at:] = [re.sub(r"(crc \w, \d)", r"\1, slot1", line) for line in self.lines[at:]]
            return
        self.op(*(["xor x, y"] if check.refin else [f"rev q, y, {n}", "xor x, q"]))
        self.op(f"mov p, {n}", "jal q, steps")
        self.lose("p", "q", "y")

    def write(self):
        s, c, tag = self.s, self.code, self.tag
        self.label(f"guess{tag}")
        if s.select:
            chip, high = self.wired("tape", "select"), s.select[0]
            self.wire(ck=chip)
            self.mode("inv_ck" if high else "", "tape")
            self.op("do 1 { fall: }", f"guard {chip} {'low' if high else 'high'}")
        self.start()
        self.take(s.send, self.run)
        if self.heard != s.send:
            self.answered()
        frames = [s.send] if self.heard == s.send else [s.send, s.reply]
        waves = {dull(s, frames, first, turn) for first, turn in product((0, 1), repeat=2)} - {None}
        if waves and frames[-1][-1].name:
            raise Limit("a wire at rest or an even wave looks like its frames")
        other = self.name("other")
        for v in sorted(waves):         # a frame with such a check in y counts for nothing
            self.op(*([f"beq y, {v}, {other}"] if v < 8192 else [f"mov q, {v}", "xor q, y", f"beq q, 0, {other}"]))
        self.op("jal q, found")
        self.lines += [f"{other}:"] * bool(waves)
        self.lose("p", "q")
        if s.select:
            self.op("guard off")
            self.wire(ck=chip)
            self.mode("inv_ck" if high else "", "tape")
            self.set("p", 2)
            self.op("do 1 { high: }")
        elif s.code == "clock":
            self.mode("sync", "tape")
            self.set("q", round(0.8 * c.t))
            self.op("do 1 { q: }")
        else:
            self.close()
        self.op("jal z, next", f"jmp guess{tag}")
        self.lines = drop(self.lines)

    def start(self):
        """until a first field"""
        s, c = self.s, self.code
        self.wire(**{"in": c.hear_on, "ck": c.watch})
        if s.code != "clock":
            if c.nrz() or c.first:
                self.mode(*c.rx(*c.nrz(), want=c.low))
            c.settle()
            if c.first:
                self.op(f"do 1 {{ {c.first}: }}")
        c.lead(None)
        if self.slow and s.code != "clock":
            c.window = None
            self.mode(*c.rx())
        c.body()

    def close(self):
        """until a line rests behind a frame"""
        c, s = self.code, self.s
        self.mode(*c.rx())
        if s.pulse and s.stop:
            self.op("do 1 { fall: ; rise: }" if c.by_mark else "do 1 { rise: }")
        self.set("p", max(2, round(0.3 * c.level * c.t)))
        self.op("do 1 { high: }")

    def answered(self):
        """an answer comes on this same wire"""
        s, c = self.s, self.code
        counts = {f.times[0] for f in s.reply if f.times}
        self.cells = {k: v for k, v in self.cells.items() if k[0] in s.send and k[0].name in counts}
        if s.code == "clock":
            if s.after[0] and not s.select and not self.slow:
                self.set("q", ceil(1.5 * c.t))
            for k in chunks(s.after[0]):
                self.op(f"do {k} {{ {c.take}: }}")
        else:
            self.close()
            self.start()
        self.take(s.reply, self.back)

    @cached_property
    def size(self):
        """most words it takes"""
        here = sum(line.startswith(" ") for line in self.lines)
        return max(here, Guess(self.text, self.tag, 0).size) if self.poly and self.slot is None else here

    @cached_property
    def rest(self):
        """clocks its wires rest, most within a frame and least between two"""
        s, c = self.s, self.code
        if s.select:                    # a frame starts with an edge of its own
            inside = 0
        elif s.pulse:
            inside = max(*s.pulse, s.stop, *s.lead)
        elif s.code in ("plain", "flip"):
            inside = max(c.still()[0] or s.gap / 2, *c.runs())
        else:
            inside = c.still()[0]
        return (inside + 0.2) * (1 + s.error) * c.t, 0.9 * s.gap * (1 - s.error) * c.t

    @property
    def movers(self):
        """wires which may move first in a frame, a bit for each"""
        s = self.s
        first = ["select"] if s.select and s.select[1] else ["select", "clock", "data"]
        return sum(1 << i for i, w in enumerate(s.wires) if w in first)

    @cached_property
    def late(self):
        """clocks its wires may rest before an answer, or between an edge of select and a frame"""
        s, c = self.s, self.code
        rests = [0, *(s.select[1:] if s.select else ())]
        if s.reply and s.code != "clock":
            rests.append(s.after[1] + max(s.stop, c.still()[1]))
        return (max(rests) + 1) * (1 + s.error) * c.t

    def bits(self, fields):
        """units of a longest frame"""
        s = self.s
        unit = max(s.pulse[0] + s.pulse[1], s.pulse[2] + s.pulse[3]) if s.pulse else 1 + (1 + s.stop) / s.char if s.char else 1
        lead = sum(s.lead) if s.pulse else len(s.lead)
        return lead + self.length(fields) * unit * (1.4 if s.stuff else 1) if fields else 0

    def held(self):
        """whether our tape holds all until a name, and no silence in a frame is too long for a replay"""
        s, c = self.s, self.code
        each = {"clock": 3, "manchester": 2, "biphase": 2, "pulse": 2}.get(s.code, 1)
        both = sum(self.length(f) + len(s.lead) for f in (s.send, s.reply) if f)
        changes = self.frames * each * (both + (s.after[0] if s.reply and s.code == "clock" else 0)) + 4
        level = c.longest() if s.code in ("plain", "flip") else s.char + 2 if s.char else max(*s.pulse, *s.lead) if s.pulse else 4
        rest = (level + (s.after[1] if s.reply else 0)) * c.t * (1 + s.error)
        return changes < HELD and rest < SILENCE

    @cached_property
    def lasts(self):
        """clocks until this guess has its frames"""
        s = self.s
        bits = self.bits(s.send) + self.bits(s.reply) + (s.after[1] if s.reply else 0) + sum(s.select[1:] if s.select else [])
        return self.frames * (bits + 4 * s.gap + 8) * self.code.t * (1 + s.error)


def drop(lines):
    """leaves out words which go to memory and are never read"""
    read = {m[1] for line in lines if (m := re.match(r"\s*ld \w, \[(my\+\d+)\]", line))}
    return [line for line in lines if not (m := re.match(r"\s*st \w, \[(my\+\d+)\]", line)) or m[1] in read]


def common(guesses):
    n = len(guesses)
    rest = min(g.rest[1] for g in guesses)
    windows = ceil(rest / LONGEST)
    last = max(g.lasts for g in guesses)
    slices = max(32, ceil(last / 20000))
    places = [f"guess{g.tag}|{g.frames - 1}<<9|{g.movers}<<11|{int(g.held())}<<15" for g in guesses] + ["keep|15<<11"]
    silence = min(LONGEST, round(60 * min(g.code.t for g in guesses)))
    return COMMON.format(silence=silence, count=n, copies=n + 1, windows=windows, window=max(2, round(rest / windows)),
                         speed=min(g.speed for g in guesses), slices=slices, slice=max(8, ceil(last / slices)),
                         polys=n + 2, places=" ".join(places), values=" ".join(str(g.poly) for g in guesses) + " 0")


def program(guesses):
    """one program with a guess for each protocol, returns text, words and two polynomials"""
    fast = sorted((g for g in guesses if g.poly), key=lambda g: -g.s.rate)[:2]
    guesses = [Guess(g.text, g.tag, fast.index(g)) if g in fast else g for g in guesses]
    text = common(guesses) + "\n".join(line for g in guesses for line in g.lines) + "\n"
    return text, asm.assemble(text), [g.poly for g in fast] + [0] * (2 - len(fast))


def patience(guesses):
    """tries a host gives one program, clocks until 0xffff, and clocks from there until a name

    a try is in vain if a pause was one within an exchange"""
    tries = 1 + 2 * any(g.late > min(g.rest[1] for g in guesses) for g in guesses)
    one = max(g.lasts / g.frames for g in guesses)
    return tries, round(1.2 * one) + 20000, round(1.2 * tries * (one + max(g.lasts for g in guesses))) + 20000


ROOM = 512 - sum(line.startswith(" ") or re.match(r"\w+: +\w", line) is not None for line in COMMON.splitlines())


def rounds(guesses):
    """fills programs, one pause and one speed of play have to suit all guesses of a program"""
    out, left = [], sorted(guesses, key=lambda g: g.rest[1])
    while left:
        now, room, later = [], ROOM, []
        for g in left:
            pause = left[0].rest[1]
            if (len(now) < GUESSES and g.size <= room and g.rest[0] <= pause and g.speed == left[0].speed
                    and (g.late > pause) == (left[0].late > pause)):
                now.append(g)
                room -= g.size
            else:
                later.append(g)
        out.append(now)
        left = later
    return out


def main():
    names = [a for a in sys.argv[1:] if a != "-o"]
    if "-o" in sys.argv:
        names.remove(sys.argv[sys.argv.index("-o") + 1])
    if not names:
        sys.exit("write which.py one.txt two.txt ... [-o program.s]")
    guesses = []
    for k, name in enumerate(names):
        try:
            with open(name) as f:
                guesses.append(Guess(f.read(), k + 1))
        except (OSError, Mistake, Limit) as e:
            sys.exit(f"{name} gives no guess, {e}")
    try:
        text, prog, poly = program(guesses)
    except asm.AsmError as e:
        sys.exit(f"these are too many, {e}")
    if "-o" in sys.argv:
        with open(sys.argv[sys.argv.index("-o") + 1], "w") as f:
            f.write(text)
        tries, first, last = patience(guesses)
        print(f"{len(prog.code)} of 512 words, polynomials {poly[0]:#x} and {poly[1]:#x}\n"
              f"stop {first} clocks after a start without 0xffff, {last} clocks after a first 0xffff, or after {tries} times 0")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
