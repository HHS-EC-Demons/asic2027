#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""line codes of describe.py, how bits of each go out and come in on our chip"""

from itertools import combinations, groupby, product
from math import ceil, floor

CLK = 60_000_000
LONGEST = 65000         # clocks one delay may last, longer waits are cut in parts
WINDOW = 60000          # and in parts of this where our chip counts bits
# clocks our chip needs from a sample to a next level change, at each speed of its tape, and before a sample 1 will do
# invented/margin.py measures these on our Verilog
AFTER = {8: 9, 4: 5, 2: 3, 1: 1}


class Limit(Exception):
    """a protocol our program cannot run, with a reason"""


def delay(clocks, what):
    if clocks > LONGEST:
        raise Limit(f"too slow, {what} lasts {clocks:.0f} clocks and one delay of our chip ends at {LONGEST}")
    return max(2, round(clocks))


def chunks(n, most=16):
    return [most] * (n // most) + [n % most] * (n % most > 0)


def pack(bits, low_first):
    """bits in order of time as a number"""
    return sum(b << (i if low_first else len(bits) - 1 - i) for i, b in enumerate(bits))


class Line:
    """a line code, b collects lines of a program"""

    first = "edge"          # event which starts a frame, or None if a first bit catches it
    level = 1               # shortest level in bits
    late = 0                # clocks from start of a frame to its first edge
    soon = 0                # fewest clocks from a last event to where a next bit starts, for codes which look for its edge
    uneven = False          # a last bit may be longer or shorter
    want = 0                # inv_in while bits come in
    turned = False          # io holds inverted bits, both ways
    ends = False            # a pause ends a broken frame
    flows = False           # words may go out as one stream
    chains = False          # a next number is loaded before a last bit has ended
    off = {}
    held = "io"             # where bits wait which have to come in
    marked = False          # our tape starts at an end of a frame, before a wire is free
    mixed_in = mixed_out = False    # bits alternate between two delays
    pace = None             # highest speed of our tape, if a program counts each clock, or 0 if no sample fits

    def __init__(self, b, s, hear, talk):
        self.b, self.s, self.hear_on, self.talk_on = b, s, hear, talk
        self.t = CLK / s.rate
        self.T = delay(self.t, "a bit")
        self.p, self.q = self.T, max(2, round(self.t / 2))      # between two samples, and from an edge to a first one
        self.low = not s.rest
        self.rest, self.mark = ("d0", "d1") if self.low else ("d1", "d0")
        self.lsb = "lsb" if s.low_first else ""
        self.watch = hear       # shows whether a line rests
        self.spare = 0 if b.tight else 9        # clocks a level may still begin late if a host takes turns
        self.setup()

    def setup(self):
        """times of a code"""

    def whole(self, ours, wanted, unit):
        """our chip counts whole clocks, a receiver stands a tenth of a unit and its clock error"""
        off, most = abs(ours - wanted), 0.1 * unit + self.s.error * wanted
        if off > most:
            raise Limit(f"too fast, a level of {wanted:.2f} clocks lasts {ours} on our chip, "
                        f"which counts whole ones, and may be off by {most:.2f}")
        self.spare = min(self.spare, most - off)

    def even(self, steps, most):
        """clocks by which any level of up to so many bits is further off than a receiver stands, if bits last so long on our chip"""
        t, worst = self.t, -self.t
        for i in range(len(steps)):
            off = 0
            for k, step in enumerate(steps[i:i + most], 1):
                off += step - t
                worst = max(worst, abs(off) - 0.1 * t - self.s.error * k * t)
        return worst

    def drift(self, bits, whole):
        """how far a sample moves in bits without a level change"""
        off = bits * self.t * self.s.error + whole * abs(self.T - self.t)
        if off > 0.3 * self.t:
            raise Limit(f"a clock error of {self.s.error * 100:.2f} percent moves a sample "
                        f"{off / self.t:.2f} bits in {bits + 0.5:.0f} bits without a level change")
        return 0.3 * self.t - off

    def bounds(self, p, most, more):
        """whole clocks from an edge to a first sample, more than one and fewer than another, if each next one comes p later

        a level lasts up to `most` bits, and if `more` a next sample belongs to another level"""
        t, e = self.t, self.s.error
        return (max(ceil(k * t * (1 + e) + 0.2 * t) - k * p for k in range(1, most + more)),
                min(floor((k + 1) * t * (1 - e) - 0.2 * t) - k * p for k in range(most)))

    def aim(self, most, more):
        """picks p and q so that our tape may play fast"""
        best = None
        for p in (floor(self.t), floor(self.t) + 1):
            soon, last = self.bounds(p, most, more)
            pace, q = self.between(soon, last)
            if best is None or (pace, last - soon) > best[0]:
                best = (pace, last - soon), p, q
        (self.pace, _), self.p, self.q = best

    @staticmethod
    def between(soon, last):
        """highest speed for a sample between two level changes, and where it stands"""
        for speed, after in AFTER.items():
            if soon + 1 <= last - after:
                return speed, (soon + 1 + last - after) // 2
        return 0, (soon + last) // 2

    def away(self, at, last):
        """a sample of a simple program, or sooner if a next level change would come too close to it on our tape"""
        return min(at, last - AFTER[self.speed()])

    def still(self):
        """bits a frame may stay at rest, within and at its end, 0 if nobody knows"""
        return 1, 1

    # ---- hearing ----
    def rx(self, *more, want=None):
        """mode while hearing, a line at rest looks high on ck"""
        want = self.want if want is None else want
        return self.lsb, "inv_in" if want else "", "inv_ck" if self.low else "", *more, "tape"

    def nrz(self):
        return ()

    def quiet(self, bits, live=False):
        """line stays at rest so long, else this starts over at h, `live` looks at pads and not at tape"""
        b, clocks = self.b, bits * self.t
        watch = self.watch.replace("tape", "uio") if live else self.watch
        b.wire(**{"in": watch, "ck": watch})
        b.mode(*[m for m in self.rx(*self.nrz(), want=self.low) if m != "tape" or not live])
        once = min(round(clocks), WINDOW)
        b.set("p", once)
        b.hear("do 1 { now: ; high: }", once, quiet=True)
        left = clocks - once
        if left > 1:
            n = ceil(left / min(0.4 * self.level * self.t, WINDOW))
            b.set("p", round(left / n))
            for k in chunks(n):
                b.hear(f"do {k} {{ p: is1 }}", left * k / n, quiet=True)

    def settle(self):
        """a differential code counts from level rest"""
        if self.nrz():
            self.b.hear("do 1 { now: get }", 1)
            self.b.op("mov y, io")

    def speed(self):
        """clocks of a line our chip may play per clock while it catches up"""
        if self.pace:
            return self.pace
        room = self.room() if self.pace is None else 0
        for s in (8, 4, 2, 1):
            if s + 1 <= room:
                return s
        raise Limit(f"too fast, a sample stands {max(room, 0):.1f} clocks from a level change and our program needs 2")

    def number(self, value, n):
        """a constant as io holds it"""
        return value ^ ((1 << n) - 1 if self.turned else 0)

    def heard(self, n):
        """moves n bits from io to y"""
        self.b.op("mov y, io")
        if self.turned:
            self.b.op(f"xor y, {(1 << n) - 1}")

    def edge(self, kind, window, act, clocks):
        """an edge which has to come within a window, and one delay may be too short for that"""
        b = self.b
        n = self.parts(window) if window else 1
        if window:
            b.set("q", ceil(window / n))
        if n > 1:
            got = b.name("got")
            for _ in range(n - 1):
                more = b.name("more")
                b.op(f"mov h, {more}")
                b.hear(f"do 1 {{ {kind}: {act}}}", 1)
                b.op(f"jmp {got}")
                b.lines.append(f"{more}:")
            b.op(f"mov h, {b.handler}")
        b.hear(f"do 1 {{ {kind}: {act}}}", clocks)
        if n > 1:
            b.lines.append(f"{got}:")
            b.op(f"mov h, {b.handler}")

    def due(self):
        """clocks after a last event when a next edge should come"""
        return ()

    def parts(self, window):
        """a window falls into delays, and no edge should come as one delay follows another"""
        n = ceil(window / LONGEST)

        def room(n):
            return min((abs(k * window / n - at) for k in range(1, n) for at in self.due()), default=self.t)
        return next((k for k in range(n, n + 8) if room(k) > 0.2 * self.t), n)

    def slowly(self, n, kind, window, sample, clocks):
        """y gets n bits one by one, its highest bit in use counts"""
        b = self.b

        def one():
            self.edge(kind, window, "" if sample else "get ", clocks)
            if sample:
                k = ceil(sample / LONGEST)
                b.set("p", round(sample / k))
                for c in chunks(k - 1):
                    b.hear(f"do {c} {{ p: }}", sample * c / k)
                b.hear("do 1 { p: get }", sample / k)
            b.op("shl y, 1", "or y, io")
        b.op("mov y, 1")
        top, outer = b.name("bit"), b.path
        b.path = []
        b.lose("p", "q")
        b.lines.append(f"{top}:")
        one()
        b.op(f"bclr y, {min(n, 15)}, {top}")
        b.path = outer + b.path * min(n, 15)
        if n == 16:
            one()
        else:
            b.op(f"and y, {(1 << n) - 1}")
        if self.s.low_first:
            b.op(f"rev y, y, {n}")

    def ready(self):
        """delays while bits come in"""

    def hear(self, n):
        self.ready()
        self.b.hear(f"do {n} {{ {self.each} }}", n * self.t)
        self.heard(n)

    def slow(self):
        """whether bits come in one by one, since one delay is too short"""
        return False

    def same(self, n):
        """n bits have to come in as `held` has these, a first other one goes on at h"""
        each, heard = self.each, self.heard
        self.each, self.heard = each.replace("get", "get ismatch"), lambda n: None
        self.hear(n)
        self.each, self.heard = each, heard

    def expect(self, bits):
        """bits of a lead, first one first"""
        for at in range(0, len(bits), 16):
            part = bits[at:at + 16]
            self.hear(len(part))
            self.b.must("y", pack(part, self.s.low_first))

    def lead(self, window):
        """what stands before a first field, `window` is None or most clocks until a first bit"""

    def body(self):
        """after a lead"""

    def settled(self):
        """after a first field"""

    def finish(self):
        """after a last bit, no edge moves a later event"""
        self.b.mode(*self.rx())

    # ---- talking ----
    def tx(self):
        return (self.lsb,)

    def begin(self, clocks, drive=True):
        """first bit starts so many clocks after last event"""
        b = self.b
        b.wire(out=self.talk_on)
        b.mode(*self.tx())
        b.path.append(("leave",))
        if b.tight and self.flows:      # half a bit is too short for both delays
            b.set("q", self.T // 2)
        b.pause(clocks - self.lead_in(), self.rest if drive else "")
        self.delays()
        if self.lead_in() > self.ahead:
            b.drive("do 1 { p: }", self.ahead)

    def lead_in(self):
        """clocks from an end of a pause to a first bit, delays and bits may need a step each"""
        return self.ahead * (1 + (0 < self.ahead < 17))

    def starts(self, due):
        """clocks until a stream has to start, `due` is 0 right behind another bit"""
        return self.ahead if due == 0 else due

    def lasts(self, n):
        """fewest clocks n bits of a stream take"""
        return n * self.t

    def delays(self):
        self.b.set("p", self.T)
        self.b.set("q", max(2, self.T // 2))

    def say(self, n, load):
        load("io")
        self.b.drive(f"do {n} {{ {self.out} }}", self.ahead, clocks=n * self.t)

    def say_parts(self, load, parts):
        """bits go out in bursts of so many, each with a delay of its own"""
        b, n = self.b, sum(k for k, _, _ in parts)
        if len(parts) > 1:
            load("y")
        done = 0
        for k, reg, clocks in parts:
            shift = done if self.s.low_first else n - done - k
            if len(parts) == 1:
                load("io")
            else:
                b.op(f"shr io, y, {shift}" if shift else "mov io, y")
            b.drive(f"do {k} {{ {self.out.replace('p:', reg + ':')} }}", clocks, clocks=k * self.t)
            done += k

    def say_lead(self):
        bits = self.s.lead
        for at in range(0, len(bits), 16):
            part = bits[at:at + 16]
            v = self.number(pack(part, self.s.low_first), len(part))
            self.say(len(part), lambda reg, v=v: self.b.op(f"mov {reg}, {v}"))

    def say_body(self):
        """after a lead"""

    def end(self, release, mark=False):
        """back to rest, returns clocks from end of a last bit to last event, below 0 if that comes first

        an answer may come soon, so with `mark` our tape starts before this wire is free, and counts from there"""
        self.delays()
        if release and mark:
            self.b.drive(f"do 1 {{ p: {self.rest} }}", self.ahead)
            self.b.op("mark uio0")
            self.b.line("do 1 { q: dz }")
            self.marked = True
            return 0
        if release:
            self.b.drive(f"do 1 {{ p: {self.rest} ; q: dz }}", self.ahead)
            return max(2, self.T // 2)
        self.b.drive(f"do 1 {{ p: {self.rest} }}", self.ahead)
        return 0


class Plain(Line):
    """level of a line is a bit, or whether it flips is"""

    each, out = "p: get", "p: put"

    def setup(self):
        super().setup()
        self.flips = self.s.code == "flip"
        self.turned = self.flips and self.s.kind == "1"
        self.want = self.flips and self.low
        self.ahead = self.T
        self.density = 1 / self.t
        self.tail = self.t / 2
        self.off = {"in": 0, "out": 0}      # clocks bits of a frame have taken too many so far
        run = self.longest()
        if not self.b.tight:
            self.whole(self.T, self.t, self.t)
            self.whole(run * self.T, run * self.t, self.t)
            self.q = self.away(self.q, self.bounds(self.T, run, True)[1])
            return
        self.aim(run, True)
        self.mixed_in, self.mixed_out = not self.pace, self.even([self.T] * run, run) > 0
        self.band = {"in": 0, "out": 0.0475 * self.t}       # a level stands twice as much, and a receiver a tenth of a bit
        if self.mixed_in:
            for self.pace in (2, 1):
                after = AFTER[self.pace]
                self.q = round((self.t * (1 - self.s.error) - after + 1) / 2)
                self.band["in"] = (self.t * (0.6 - (2 * run - 1) * self.s.error) - after - 3) / 4
                if self.band["in"] > 0.75:
                    break

    def mix(self, n, way):
        """n bits as bursts of one delay each, all of which end within a band around where these should, and a last one next to it"""
        t, low, parts = self.t, floor(self.t), []
        long = min(n, max(0, round(n * (t - low) - self.off[way])))     # so many bits take one clock more
        for left in range(n, 0, -1):
            clocks = parts[-1][1] if parts else 0
            if abs(self.off[way] + clocks - t) > self.band[way]:
                clocks = low + (self.off[way] < 0)
            if long in (0, left):
                clocks = low + (long > 0)
            if not parts or parts[-1][1] != clocks:
                parts.append([0, clocks])
            parts[-1][0] += 1
            long -= clocks > low
            self.off[way] += clocks - t
        self.b.path.append(("bits", way, [clocks for k, clocks in parts for _ in range(k)]))
        return parts

    def check(self, heard, said):
        """each level of a frame with these delays is right, and no sample comes close to a level change"""
        t, e, run, after = self.t, self.s.error, self.longest(), AFTER[self.pace]
        if self.mixed_out and self.even(said[1:], run) > 0:
            raise Limit("too fast, a level lasts too many clocks or too few with any delays")
        for i in range(len(heard) + 1 if self.mixed_in else 0):
            at = self.q
            for k, step in enumerate([0] + heard[i:i + run]):
                at += step
                late = k < run and at + after > floor((k + 1) * t * (1 - e) - 0.2 * t)
                if late or k and at - 1 < ceil(k * t * (1 + e) + 0.2 * t):
                    raise Limit("too fast, a sample stands too close to a level change with any delays")

    def nrz(self):
        return ("nrzi",) if self.flips else ()

    def still(self):
        s = self.s
        if s.stuff and (s.stuff[1] == "equal" or self.flips):
            return (s.stuff[0] + self.flips,) * 2
        return 0, max(self.b.length(s.send), self.b.length(s.reply))

    def runs(self):
        """bits each level of a lead lasts"""
        level, levels = 0, []
        for b in self.s.lead:
            level = level ^ (b == int(self.s.kind)) if self.flips else b
            levels.append(level)
        return [len(list(g)) for _, g in groupby(levels)]

    def longest(self):
        """bits a level may last, and one at end of a lead goes on, since stuffing counts from a next bit"""
        runs, (within, most) = self.runs(), self.still()
        return max(*runs, runs[-1] + (self.s.stuff[0] if within else most))

    def room(self):
        run = self.longest()
        return self.drift(run - 0.5, run - 1)

    def stuffing(self):
        n, kind = self.s.stuff
        if n > 7:
            raise Limit(f"our chip stuffs after 1 to 7 bits, not after {n}")
        if kind != "equal" and (kind == "zeros") != self.turned:
            raise Limit(f"our program stuffs after ones, or after zeros in code flip 1, not after {kind} here")
        return f"stuff={n}", "same" if kind == "equal" else ""

    def ready(self):
        self.b.set("p", self.p)
        self.b.set("q", self.q)

    def hear(self, n):
        if not self.mixed_in:
            super().hear(n)
            return
        b, done = self.b, 0
        b.set("q", self.q)
        for k, clocks in self.mix(n, "in"):
            if done and not self.s.low_first:       # bits so far stand above new ones
                b.op(f"shl io, y, {k}")
            b.set("p", clocks)
            b.hear(f"do {k} {{ {self.each} }}", k * self.t)
            if done and self.s.low_first:
                b.op(f"shl p, io, {done}", "or y, p")
                b.lose("p")
            else:
                b.op("mov y, io")
            done += k
        if self.turned:
            b.op(f"xor y, {(1 << n) - 1}")

    def say(self, n, load):
        if self.mixed_out:
            self.say_parts(load, [(k, "pq"[clocks > self.t], clocks) for k, clocks in self.mix(n, "out")])
        else:
            super().say(n, load)

    def delays(self):
        if self.mixed_out:
            self.b.set("p", floor(self.t))
            self.b.set("q", floor(self.t) + 1)
        else:
            super().delays()

    def end(self, release, mark=False):
        if not self.mixed_out:
            return super().end(release, mark)
        (_, clocks), = self.mix(1, "out")
        reg, other = "pq" if clocks < self.t else "qp"
        if release:
            self.b.set(other, self.T // 2)
        if release and not mark:
            self.b.drive(f"do 1 {{ {reg}: {self.rest} ; {other}: dz }}", clocks)
            return self.T // 2
        self.b.drive(f"do 1 {{ {reg}: {self.rest} }}", clocks)
        if release:
            self.b.op("mark uio0")
            self.b.line(f"do 1 {{ {other}: dz }}")
            self.marked = True
        return 0

    def lead(self, window):
        b = self.b
        b.mode(*self.rx(*self.nrz(), "sync"))
        self.ready()
        b.hear("do 1 { q: get }", self.t / 2)
        b.op("mov y, io")
        self.expect(self.s.lead[1:])

    def body(self):
        if self.s.stuff:
            self.b.mode(*self.rx(*self.nrz(), "sync", *self.stuffing()))

    def tx(self):
        return self.lsb, *self.nrz()

    def say_body(self):
        if self.s.stuff:
            self.b.mode(*self.tx(), *self.stuffing())


class Halves(Line):
    """a bit may flip in its middle"""

    level = 0.5
    ends = True
    flows = True

    def setup(self):
        super().setup()
        self.ahead = self.T - self.T // 2       # from a middle to next bit
        self.density = 2 / self.t
        self.whole(self.T, self.t, self.t / 2)
        for half in self.ahead, self.T // 2:
            self.whole(half, self.t / 2, self.t / 2)
        self.p, self.q = round(self.t * 0.75), round(self.t / 2)
        if self.b.tight:            # a sample stands between two edges half a bit apart
            t, e = self.t, self.s.error
            self.pace, self.p = self.between(ceil(t / 2 * (1 + e) + 0.1 * t), floor(t * (1 - e) - 0.1 * t))
            self.q = round(1.25 * t) - self.p       # an edge is missing if it is so late, wherever a sample stands
        else:
            self.p = self.away(self.p, floor(self.t * (1 - self.s.error) - 0.1 * self.t))

    def room(self):
        return self.t * (0.15 - 0.75 * self.s.error) - 0.5

    def ready(self):
        self.b.set("p", self.p)
        self.b.set("q", self.q)

    def delays(self):
        self.b.set("p", self.ahead)
        self.b.set("q", self.T // 2)


class Manchester(Halves):
    each = "p: ; edge: get"

    def setup(self):
        super().setup()
        rise = self.s.kind == "rise"
        self.out = "p: putn ; q: put" if rise else "p: put ; q: putn"
        self.tail = self.t / 2
        self.want = rise
        # a first bit which starts at level rest shows no edge before its middle
        if (self.s.lead[0] == 1) == (self.s.rest != rise):
            self.late = self.t / 2

    def lead(self, window):
        b, bits = self.b, self.s.lead
        b.mode(*self.rx("limit"))
        first, last = round(self.t / 4), round(self.t / 2)
        if b.tight and not self.late:       # so soon that our tape may play on to a middle at this speed
            first, last = min(first, floor(self.t / 2 * (1 - self.s.error) - 0.1 * self.t) - AFTER[self.pace]), first + last
            last -= first
            if first < 2:
                raise Limit("too fast, a middle of a first bit comes too soon after its start")
        b.set("q", last)
        if not self.late:
            b.set("p", first)
            b.hear("do 1 { p: ; edge: get }", self.t / 2)
            self.heard(1)
            b.must("y", bits[0])
        self.expect(bits[1:])


class Biphase(Halves):
    each = "edge: ; p: get"

    def setup(self):
        super().setup()
        self.turned = self.s.kind == "0"
        self.out = "p: dflip ; q: putn"
        self.tail = self.t / 4
        self.want = self.low

    def nrz(self):
        return ("nrzi",)

    def tx(self):
        return self.lsb, "nrzi"

    def lead(self, window):
        b, bits = self.b, self.s.lead
        b.mode(*self.rx("nrzi", "limit"))
        self.ready()
        b.hear("do 1 { p: get }", 0.75 * self.t)
        self.heard(1)
        b.must("y", bits[0])
        self.expect(bits[1:])


class Uart(Line):
    first = None
    ends = True
    each = "p: get"
    start = "p"             # delay before a start bit
    held = "x"              # each burst takes a word out of io, also one for a start bit

    def setup(self):
        super().setup()
        self.ahead = self.T
        self.want = self.low
        n = self.s.char + (self.s.parity is not None) + 1       # samples after a first one, in whole clocks
        self.density = 1 / self.t
        self.out = "p: putn" if self.low else "p: put"
        self.pause = (self.s.stop + 1) * self.t
        run = self.still()[1]
        if self.b.tight:
            self.aim(n + 1, False)
            self.ways()
        else:
            self.whole(self.T, self.t, self.t)
            self.whole(run * self.T, run * self.t, self.t)
            # a last sample is for a stop bit, and a next character begins behind all of these
            last = floor((n + self.s.stop) * self.t * (1 - self.s.error) - 0.2 * self.t) - n * self.p
            self.q = self.away(self.q, min(self.bounds(self.p, n, True)[1], last))
        self.tail = (n + self.s.stop) * self.t - self.q - n * self.p

    def ways(self):
        """delays for a start bit, for parts of a character and for stop bits, so that no level is too long or too short"""
        n, stop, low, best = self.still()[1] - self.s.stop, self.s.stop, floor(self.t), None
        for cuts in ((), *((i,) for i in range(1, n)), *combinations(range(1, n), 2)):     # as few bursts as will do
            ends = (0, *cuts, n)
            sizes = [b - a for a, b in zip(ends, ends[1:])]
            for p, start, rest in product((low, low + 1), "pq", "pq"):
                at = {"p": p, "q": 2 * low + 1 - p}
                steps = [at["pq"[i % 2]] for i, k in enumerate(sizes) for _ in range(k)]
                off = self.even(steps + [at[rest]] * stop + [at[start]], n + 1 + stop)
                if best is None or off < best[0]:
                    best = off, at, sizes, start, rest
            if best[0] <= 0:
                break
        else:
            raise Limit(f"too fast, a level of a character is {best[0]:.2f} clocks off with any delays")
        _, self.at, sizes, self.start, self.stops = best
        self.parts_of = [(k, "pq"[i % 2], self.at["pq"[i % 2]]) for i, k in enumerate(sizes)]

    def still(self):
        return (self.s.char + (self.s.parity is not None) + self.s.stop,) * 2

    def room(self):
        n = self.s.char + (self.s.parity is not None)
        return self.drift(n + 1.5, n + 1)

    def due(self):
        return ((self.s.stop - 0.5) * self.t,)

    def lead(self, window):
        self.window, self.soon = max(window, self.pause) if window else None, 0
        self.b.mode(*self.rx("limit" if window else ""))

    def settled(self):
        self.b.mode(*self.rx("limit"))
        self.window = self.pause

    def hear(self, n):
        b = self.b
        b.set("p", self.p)
        self.edge("fall", self.window, "", self.soon)
        self.soon = (self.s.stop - 0.5) * self.t
        b.set("q", self.q)
        b.hear("do 1 { q: is0 }", self.t / 2)
        if "ismatch" in self.each:
            b.op("mov io, x")
        b.hear(f"do {n} {{ {self.each} }}", n * self.t)
        b.hear("do 1 { p: is1 }", self.t)
        self.heard(n)

    def say(self, n, load):
        b = self.b
        if b.tight:
            b.drive(f"do 1 {{ {self.start}: {self.mark} }}", self.at[self.start])
            self.say_parts(load, self.parts_of)
            b.drive(f"do {self.s.stop} {{ {self.stops}: {self.rest} }}", self.at[self.stops])
            return
        b.drive(f"do 1 {{ p: {self.mark} }}", self.T)
        load("io")
        b.drive(f"do {n} {{ {self.out} }}", self.T, clocks=n * self.t)
        b.drive(f"do {self.s.stop} {{ p: {self.rest} }}", self.T)

    def delays(self):
        if not self.b.tight:
            super().delays()
            return
        for reg, clocks in self.at.items():
            self.b.set(reg, clocks)

    def end(self, release, mark=False):
        last = self.at[self.start] if self.b.tight else self.T
        if release:
            self.b.drive(f"do 1 {{ {self.start}: dz }}", last)
            return 0
        return -last


class Pulse(Line):
    """a mark and a space for each bit, one of which tells it"""

    ends = True

    def setup(self):
        s, t = self.s, self.t
        m0, s0, m1, s1 = s.pulse
        if m0 == m1 and s0 == s1:
            raise Limit("a 0 and a 1 look alike")
        self.first = "fall" if s.lead else None
        self.level = min(m0, s0, m1, s1, s.stop or m0, *s.lead)
        self.by_mark = m0 != m1
        if not self.by_mark and not s.stop:
            raise Limit("a last space has no end, so code pulse needs stop and a mark")
        # a sample stands between both lengths, and before what follows a shorter one ends
        a, c = sorted((m0, m1) if self.by_mark else (s0, s1))
        after = (s0 if m0 < m1 else s1) if self.by_mark else min(m0, s.stop)
        self.near = min(c - a, after) / 2
        self.sample = round((a + self.near) * t)
        longer = m1 > m0 if self.by_mark else s1 > s0
        self.want = (self.low if self.by_mark else s.rest) != longer
        self.edge_on = "fall" if self.by_mark else "rise"
        self.each = f"{self.edge_on}: ; p: get"
        self.sends = [round(k * t) for k in s.pulse]
        for k in (*s.pulse, *s.lead):
            self.whole(round(k * t), k * t, t)
        self.sample = self.away(self.sample, floor((a + 2 * self.near) * t * (1 - s.error) - 0.2 * t))
        most = max(m0 + s0, m1 + s1) if self.by_mark else max(s0, s1) + max(m0, s.stop)
        self.pause = max(most * (1 + s.error) * t - self.sample + self.level * t / 2, (s.stop + 0.5) * t)
        self.density = 2 / (min(m0 + s0, m1 + s1) * t)
        self.span = min(m0 + s0, m1 + s1) * t       # every bit may be a short one
        self.uneven = not s.stop
        self.tail = self.ahead = 0
        self.chains = max(self.sends) <= LONGEST

    def still(self):
        s = self.s
        return max(s.pulse[1], s.pulse[3], *s.lead[1:]), 0 if s.stop else max(s.pulse[1], s.pulse[3])

    def room(self):
        lead = [(n * (0.25 - self.s.error) - 0.2) * self.t - 0.5 for n in self.s.lead]      # see hold
        return min([(self.near - 0.2) * self.t - self.sample * self.s.error - 0.5, *lead])

    def due(self):
        m0, s0, m1, s1 = self.s.pulse
        return [n * self.t - self.sample for n in (m0 + s0, m1 + s1)] + [0.25 * n * self.t for n in self.s.lead[1:]]

    def hold(self, units, level, last):
        """a level of a lead lasts so many units, `last` is an edge which ends it, returns clocks left if nothing looks for this edge"""
        b, clocks = self.b, units * self.t
        slack = min(0.25 * clocks, WINDOW / 2)
        n = ceil((clocks - slack) / WINDOW)
        b.set("p", round((clocks - slack) / n))
        for k in chunks(n):
            b.hear(f"do {k} {{ p: {level} }}", (clocks - slack) * k / n)
        if last:
            b.set("q", round(2 * slack))
            b.hear(f"do 1 {{ {last}: }}", slack)
        return slack

    def lead(self, window):
        b, bits = self.b, self.s.lead
        b.mode(*self.rx("limit" if bits or window else ""))
        self.window, self.soon = max(window, self.pause) if window else None, 0 if self.by_mark else self.s.pulse[0] * self.t
        if bits:
            rest = "is0" if self.want == self.s.rest else "is1"
            self.hold(bits[0], "is1" if rest == "is0" else "is0", "rise")
            self.soon += self.hold(bits[1], rest, "")
            # a first mark comes a quarter of this space later
            self.window = self.pause + 0.5 * bits[1] * self.t

    def settled(self):
        self.b.mode(*self.rx("limit"))
        self.window = self.pause

    def slow(self):
        return max(self.sample, self.window or 0) > LONGEST

    def hear(self, n):
        soon, self.soon = self.soon, self.span - self.sample       # a short bit may stand before a next one
        if self.slow():
            self.slowly(n, self.edge_on, self.window, self.sample, min(soon, self.soon))
            self.keep(n)
            return
        self.b.set("p", self.sample)
        if self.window:
            self.b.set("q", ceil(self.window))
        self.b.hear(f"do {n} {{ {self.each} }}", soon + (n - 1) * self.span + self.sample)
        self.heard(n)
        self.keep(n)

    def keep(self, n):
        """a last bit tells when a frame ends if no mark does"""
        if self.uneven:
            b, s = self.b, self.s
            f, self.last = (s.send if b.role == "device" else s.reply)[-1], n - 1 if s.low_first else 0
            if s.low_first and f.times and not min(s.words(f)):     # a field before this one may end a frame, so both use one bit
                self.last = 15
                if n < 16:
                    b.op(f"shl q, y, {16 - n}", f"st q, [{b.cell('last')}]")
                    b.lose("q")
                    return
            b.op(f"st y, [{b.cell('last')}]")

    def rest_of(self):
        """time goes on to end of a last bit"""
        b, (m0, s0, m1, s1) = self.b, self.s.pulse
        one, on = b.name("one"), b.name("on")
        b.op(f"ld y, [{b.cell('last')}]", f"bset y, {self.last}, {one}")
        path, ways = b.path, []
        for k, units in ((0, m0 + s0), (1, m1 + s1)):
            b.path = []
            ways.append((units, k, b.path))
            b.lines += [f"{one}:"] if k else []
            left = units * self.t - self.sample
            n = ceil(left / LONGEST)
            b.lose("p")
            b.set("p", max(2, round(left / n)))
            for c in chunks(n):
                b.hear(f"do {c} {{ p: }}", left * c / n, quiet=True)
            if not k:
                b.op(f"jmp {on}")
        b.lines.append(f"{on}:")
        b.lose("p", "y")
        b.path = path + min(ways)[2]    # a shorter last bit leaves less time

    def finish(self):
        if self.uneven:
            self.rest_of()
        if self.s.stop and self.by_mark and self.window > LONGEST:
            self.edge("fall", self.window, "", self.soon)
            super().finish()
            self.b.hear("do 1 { rise: }", self.s.stop * self.t)
        elif self.s.stop and self.by_mark:
            self.b.set("q", ceil(self.window))
            self.b.hear("do 1 { fall: ; rise: }", self.soon + self.s.stop * self.t)
        elif self.s.stop:               # a stop mark follows a last space
            self.edge("rise", self.window, "", self.soon + (self.s.stop - self.s.pulse[0]) * self.t)
        super().finish()

    # ---- talking ----
    def begin(self, clocks, drive=True):
        self.b.wire(out=self.talk_on)
        self.b.mode(self.lsb)
        self.b.path.append(("leave",))
        self.space = clocks if clocks <= 30000 else min(clocks - 100, 30000)    # what p holds, and a pause before has time to end
        if clocks > self.space:
            self.b.pause(clocks - self.space, self.rest if drive else "")
        self.b.set("p", self.space)
        if self.s.lead:
            self.b.set("q", round(self.s.lead[0] * self.t / ceil(self.s.lead[0] * self.t / WINDOW)))

    def say_lead(self):
        b = self.b
        if not self.s.lead:
            return
        clocks = self.s.lead[0] * self.t
        n = ceil(clocks / WINDOW)
        b.set("q", round(clocks / n))
        b.drive(f"do 1 {{ p: {self.mark} }}", self.space)
        for k in chunks(n - 1):
            b.drive(f"do {k} {{ q: }}", b.have["q"])
        b.drive(f"do 1 {{ q: {self.rest} }}", b.have["q"])
        clocks = self.s.lead[1] * self.t
        n = ceil(clocks / WINDOW)
        self.space = round(clocks / n)
        b.set("p", self.space)
        for k in chunks(n - 1):
            b.drive(f"do {k} {{ p: }}", self.space)

    def say(self, n, load):
        """a loop over bits, y holds them and x counts"""
        b = self.b
        m0, s0, m1, s1 = self.sends
        marks = m0 != m1 or m0 > LONGEST
        load("y")
        if n > 1:
            b.op(f"mov x, {n}")
        if not marks:
            b.set("q", m0)
        top, one, on = b.name("bit"), b.name("one"), b.name("on")
        b.wait(1 + marks, self.space)
        for _ in range(n - 1):
            b.wait(5 + marks, min(s0, s1, LONGEST // 2))
        b.wait(2 + 2 * (n > 1), None)
        b.lines += [f"{top}:"] if n > 1 else []
        b.line(f"bset y, {0 if self.s.low_first else n - 1}, {one}")
        left = []
        for k, m, s in ((0, m0, s0), (1, m1, s1)):
            b.lines += [f"{one}:"] if k else []
            self.mark_out(m, marks)
            parts = ceil(s / LONGEST)
            left.append(round(s / parts))
            b.line(f"mov p, {left[-1]}")
            for c in chunks(parts - 1):
                b.line(f"do {c} {{ p: }}")
            if not k:
                b.line(f"jmp {on}")
        b.lines.append(f"{on}:")
        if n > 1:
            b.line("shr y, 1" if self.s.low_first else "shl y, 1")
            b.line(f"dec x, {top}")
        b.lose("p", "x", "y", *(["q"] if marks else []))
        self.space, self.left = min(left), max(left)

    def marks(self):
        """q holds a mark if all last equally long"""
        m0, _, m1, _ = self.sends
        if m0 == m1:
            self.b.set("q", m0)

    def bits(self, n, load):
        """n bits of y go out, x counts all but a last one, and `load` gets a next number while a last mark stands"""
        b, (m0, s0, m1, s1) = self.b, self.sends
        near = int(s1 < s0)             # code for a bit with a shorter space comes last, so it needs no jump
        ways = ((m1, s1), (m0, s0))[::-1 if near else 1]

        def each(then, on, top=""):
            way = b.name("bit")
            b.op(f"{'bset' if near else 'bclr'} y, {0 if self.s.low_first else n - 1}, {way}")
            path = b.path
            for k, (mark, space) in enumerate(ways):
                b.path = list(path)     # both ways take equal steps
                b.lines += [f"{way}:"] if k else []
                if m0 != m1:
                    b.op(f"mov q, {mark}")
                b.line(f"do 1 {{ p: {self.mark} }}")
                b.path.append(("drive", "left", min(s0, s1)))
                b.op(f"mov p, {space}")
                then()
                b.drive(f"do 1 {{ q: {self.rest} }}", min(m0, m1))
                if top:
                    b.op(f"dec x, {top}")
                if not k:
                    b.line(f"jmp {on}")
            self.space = min(ways[0][1] - 3, ways[1][1])        # this jump counts here
            b.path.append(("left", self.space))
            b.lines.append(f"{on}:")
        self.marks()
        if n > 1:
            top, path = b.name("bit"), b.path
            b.lines.append(f"{top}:")
            b.path = []
            each(lambda: b.op("shr y, 1" if self.s.low_first else "shl y, 1"), b.name("on"), top)
            b.path = path + b.path * (n - 1)
        each(load, b.name("on"))
        self.left = max(s0, s1)

    def mark_out(self, clocks, load=True):
        """p clocks after last event a mark starts and lasts so long"""
        b, parts = self.b, ceil(clocks / LONGEST)
        if load:
            b.line(f"mov q, {round(clocks / parts)}")
        if parts == 1:
            b.line(f"do 1 {{ p: {self.mark} ; q: {self.rest} }}")
            return
        b.line(f"do 1 {{ p: {self.mark} }}")
        for c in chunks(parts - 1):
            b.line(f"do {c} {{ q: }}")
        b.line(f"do 1 {{ q: {self.rest} }}")

    def end(self, release, mark=False):
        b = self.b
        if self.s.stop:
            b.wait(1, self.space)
            self.mark_out(round(self.s.stop * self.t))
            b.lose("q")
            if release and mark:
                b.op("mark uio0")
                b.set("p", max(11, self.T // 2))
                b.line("do 1 { p: dz }")
                self.marked = True
                return 0
            if release:
                b.set("p", max(11, self.T // 2))
                b.drive("do 1 { p: dz }", b.have["p"])
                return b.have["p"]
            return 0
        if release:
            b.drive("do 1 { p: dz }", self.space)
            return 0
        return -self.left


class Clocked(Line):
    """bits follow a clock wire, rest looks high on ck, so a first edge falls"""

    first = None
    level = 0.5
    ends = True

    def setup(self):
        super().setup()
        self.take, self.shift = ("fall", "rise") if self.s.kind == "first" else ("rise", "fall")
        self.each, self.out = f"{self.take}: get", f"{self.shift}: put"
        self.ahead = self.T
        self.whole(self.T - self.T // 2, self.t / 2, self.t / 2)
        self.spare = 0          # an edge of this clock waits for nobody
        self.density = 3 / self.t
        self.tail = 0
        self.hold = max(2, round(0.92 * self.T) - 3)    # a last bit lasts so long, and 3 clocks go by on both ways
        self.watch = self.b.wired("tape", "clock")
        self.flows = self.b.role == "device"    # a controller gives this clock, so its own words are never late

    def soonest(self, halves):
        """fewest clocks so many halves of a clock take, a clock of another side strays a tenth at both ends"""
        if self.b.role == "controller":
            return halves * self.T // 2
        return (halves * (1 - self.s.error) - 0.2) * self.t / 2 - 1

    def room(self):
        return 100

    def lead(self, window):
        self.b.mode(*self.rx())

    def settled(self):
        """a frame without a select ends once its clock stops"""
        if not self.s.select:
            self.b.mode(*self.rx("limit"))

    def slow(self):
        return not self.s.select and 1.5 * self.t > LONGEST

    def hear(self, n):
        pause = None if self.s.select else 1.5 * self.t
        if self.slow():
            self.slowly(n, self.take, pause, 0, self.t)
            return
        if pause:
            self.b.set("q", ceil(pause))
        super().hear(n)

    def tx(self):
        return self.lsb, "inv_ck" if self.low else ""

    def starts(self, due):
        return self.soonest(2) if due == 0 else due

    def lasts(self, n):
        return self.soonest(2 * n)

    def say(self, n, load, due=0):
        """a first bit of a frame stands on its wire before a first edge if that edge takes it"""
        load("io")
        now = " now" if due is None and self.s.kind == "first" else ""
        self.b.drive(f"do {n}{now} {{ {self.out} }}", self.soonest(2) if due == 0 else due,
                     clocks=self.soonest(2 * n - 1))


KINDS = {"plain": Plain, "flip": Plain, "manchester": Manchester, "biphase": Biphase,
         "uart": Uart, "pulse": Pulse, "clock": Clocked}
