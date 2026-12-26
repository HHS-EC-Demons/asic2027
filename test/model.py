# SPDX-License-Identifier: Apache-2.0
"""reference model of this chip, written from docs/isa.md without its rtl

time is counted in rising clock edges. instruction timing is not fixed by a manual,
so Timing picks it, and only results equal under every Timing can be held against rtl
"""

import copy
import heapq
import random

X, Y, Z, P, Q, IO, T, H, PINS, MODE, GUARD, ID, STAT, PC, NOW, ZERO = range(16)
M16 = 0xFFFF
SEE = 2         # clocks from a pad change just after a clock edge to a level inside
PAD = 1         # clocks from an event to its pad change
COUNT = 2       # clocks from reset to a count of 0 in now
NET = 1         # clocks from an event to a net level inside
NONE = 31

# where rtl does something else than its manual, each can be turned off
QUIRKS = {
    "early high",       # a rise of ck between bursts is missed, so high counts from last event
    "y in crc",         # crc without wide still shifts y into x
    "endless burst",    # a burst that moves no bits never ends while a stuffed bit is due
}


class Timing:
    """clocks each instruction takes, drawn from lo to hi"""

    def __init__(self, lo=3, hi=3, seed=0):
        self.lo, self.hi = lo, hi
        self.rand = random.Random(seed)

    def __call__(self):
        return self.rand.randint(self.lo, self.hi)


def reverse(v, n=16):
    return int(f"{v:0{n}b}"[::-1], 2)


def alu(fn, a, b):
    if fn == 0:
        return b
    if fn == 1:
        return a + b & M16
    if fn == 2:
        return a - b & M16
    if fn == 3:
        return a & b
    if fn == 4:
        return a | b
    if fn == 5:
        return a ^ b
    if fn == 6:
        return a << (b & 15) & M16
    if fn == 7:
        return a >> (b & 15)
    if fn == 8:
        return reverse(a) >> (b & 15)
    if fn == 9:
        return bin(a & b).count("1") & 1
    raise ValueError(f"no such function {fn}")


def crc(state, poly, data, bits):
    for i in range(bits):
        low = (state ^ data >> i) & 1
        state = state >> 1 ^ (poly if low else 0)
    return state


def holds(cond, a, n):
    """branch and claim conditions"""
    return [a == n, a != n, a < n, a >= n, a >> (n & 15) & 1 == 1, a >> (n & 15) & 1 == 0,
            a != 1, True][cond]


class Mode:
    """line coding options in a mode word"""

    def __init__(self, v):
        self.word = v
        self.inv_in, self.inv_ck, self.inv_out = v & 1, v >> 1 & 1, v >> 2 & 1
        self.lsb, self.nrzi, self.diff = v >> 3 & 1, v >> 4 & 1, v >> 5 & 1
        self.od, self.sync, self.limit = v >> 6 & 1, v >> 7 & 1, v >> 8 & 1
        self.stuff, self.same, self.tape = v >> 9 & 7, v >> 12 & 1, v >> 13 & 1


AT_ONCE, ON_P, ON_Q, RISE, FALL, EDGE, HIGH = range(1, 8)
PUT, PUTN, D0, D1, DZ, DCOPY, DFLIP = range(1, 8)
IS0, IS1, ISOUT, ISMATCH, ISSAME, ISFLIP, ISPAIR = range(1, 8)


class Event:
    def __init__(self, v):
        self.trig, self.get = v >> 9, v >> 8 & 1
        self.data, self.ck, self.claim = v >> 5 & 7, v >> 3 & 3, v & 7


class Burst:
    def __init__(self, w, start):
        self.first, self.stream, self.n = w >> 29 & 1, w >> 28 & 1, (w >> 24 & 15) + 1
        self.events = [Event(w >> 12 & 0xFFF)] + ([Event(w & 0xFFF)] if w & 0xFFF else [])
        self.puts = any(e.data in (PUT, PUTN) or e.claim == ISMATCH for e in self.events)
        self.gets = any(e.get for e in self.events)
        self.start = self.armed = start     # first clock an event may fire, and current event
        self.at = self.round = self.word = self.got = self.bit = 0
        self.moved = None       # time of next event after an edge in sync mode


class Thread:
    def __init__(self, slot, pc):
        self.slot, self.pc = slot, pc
        self.r = [0] * 16
        self.mode = Mode(0)
        self.t = self.late = 0
        self.run = None
        self.failed = False     # a burst failed and h is still to be taken
        self.out = self.word = None     # waiting to go out, and delivered
        self.last = 0           # level at last get
        self.count = self.prior = 0     # bits counted for stuffing
        self.pending = {}
        self.held = {}          # levels this thread drives
        self.family = {self}
        self.ready = 0
        self.blocked = False

    @property
    def alone(self):
        return len(self.family) == 1

    def copy(self, slot):
        th = copy.copy(self)
        th.slot, th.r, th.run = slot, list(self.r), copy.copy(self.run)
        th.pending, th.held = dict(self.pending), dict(self.held)
        return th


class Model:
    """whole chip, with pads of an outside world where any low wins on uio"""

    def __init__(self, code, data=None, polys=(0, 0), timing=None, quirks=QUIRKS):
        self.code = list(code) + [3 << 30] * (512 - len(code))
        self.mem = [None] * 512
        for k, v in (data or {}).items():
            self.mem[k] = v
        self.polys, self.quirks = polys, quirks
        self.timing = timing or Timing()
        self.queues = [[] for _ in range(8)]
        self.threads = {}
        self.done = {}          # threads that ended, by slot
        self.now = 0
        self.irq = 0
        self.seq = 0
        self.soon = []          # changes on their way, by clock
        self.outside = 0xFFFF   # levels driven from outside, uio then ui
        self.wires = {w: 1 for w in range(8, 14)} | {w: None for w in (*range(8), *range(16, 20))}
        self.lv = self.was = 0xFFFFFF   # levels seen inside, now and one clock ago
        self.since = [-1 << 20] * 32    # clock of last change seen
        self.trace = {}         # pad changes, wire to list of clock and level, None is released
        self.tape = None
        self.step = 1
        self.active = True

    # ---- wires ----
    def later(self, c, what, w, v):
        self.seq += 1
        heapq.heappush(self.soon, (c, self.seq, what, w, v))

    def wave(self, changes):
        """outside levels as clock, wire, level"""
        for c, w, v in changes:
            self.later(c, "outside", w, v)

    def pad(self, w):
        v = self.wires.get(w) if w < 8 else None
        return (self.outside >> w & 1) & (1 if v is None else v)

    def arrive(self, c, what, w, v):
        if what == "see":
            if self.lv >> w & 1 != v:
                self.lv ^= 1 << w
                self.since[w] = c
                self.active = True
            return
        before = self.pad(w) if w < 16 else None
        if what == "outside":
            self.outside = self.outside & ~(1 << w) | v << w
        else:
            if self.wires[w] == v:
                return
            self.wires[w] = v
            if w < 16:
                self.trace.setdefault(w, []).append((c, v))
        if w < 16 and self.pad(w) != before:
            self.later(c + SEE, "see", w, self.pad(w))

    def wire(self, w, v, c):
        """drive a wire low or high, or release it with None"""
        if w >= 16:
            self.later(c + NET, "see", w, 1 if v is None else v)
        elif w >= 8 and v is None:
            return              # an output pin cannot be released
        self.later(c + PAD, "out", w, v)

    def drive(self, th, w, v, c, raw=False):
        if w == NONE:
            return
        if th.mode.od and v == 1 and not raw:
            v = None
        if th.alone and self.live(th, c):
            self.wire(w, v, c)
            th.pending.pop(w, None)
        else:
            th.pending[w] = v
        th.held[w] = v

    # ---- bursts ----
    def highest(self, th):
        """when ck will have been high for long enough"""
        since = self.since[th.r[PINS] >> 5 & 31]
        if "early high" in self.quirks and since <= th.run.armed:
            since = th.t
        return max(since, th.t) + th.r[P]

    def port(self, th, c):
        """run a burst for one clock, False is a failed claim"""
        b, m, r = th.run, th.mode, th.r
        now = self.tape["at"] if m.tape and self.tape else c
        step = max(self.step, 1) if m.tape else 1
        wi, wk = r[PINS] & 31, r[PINS] >> 5 & 31
        inp, old = (self.lv >> wi & 1) ^ m.inv_in, (self.was >> wi & 1) ^ m.inv_in
        ck, ck_old = (self.lv >> wk & 1) ^ m.inv_ck, (self.was >> wk & 1) ^ m.inv_ck
        if r[GUARD] & 64 and (self.lv >> (r[GUARD] & 31) & 1) == r[GUARD] >> 5 & 1:
            return False
        e = b.events[b.at]
        trig = AT_ONCE if b.first else e.trig
        if m.sync and ck != ck_old:
            b.moved = now + r[Q]
        due = now
        if trig in (ON_P, ON_Q):
            due = th.t + r[P if trig == ON_P else Q] if b.moved is None else b.moved
            if now < due:
                return True
            if due <= now - step:
                th.late = 1
        elif trig == HIGH:
            if not ck or now < self.highest(th):
                return True
        elif trig in (RISE, FALL, EDGE):
            if e.claim == ISSAME and old != th.last:
                return False
            if ck == ck_old or trig != EDGE and ck != (trig == RISE):
                return not (m.limit and now >= th.t + r[Q])
            inp = old           # in is sampled one clock before an edge
        b.first, b.moved, b.armed, th.t = 0, None, c + 1, due
        self.active = True
        return self.fire(th, b, e, inp, ck, c)

    def fire(self, th, b, e, inp, ck, c):
        m = th.mode
        at = b.round if m.lsb else b.n - 1 - b.round
        extra = m.stuff and th.count >= m.stuff and (b.puts or b.gets)  # this round is stuffed
        out = (th.prior ^ 1 if m.same else 0) if extra else b.word >> at & 1
        bit = int(inp == th.last) if m.nrzi else inp
        wo = th.r[PINS] >> 10 & 31
        mine = th.held.get(wo, 0)
        mine = (1 if mine is None else mine) ^ m.inv_out
        if e.get and extra and not b.puts and bit != out:
            return False
        if not [True, inp == 0, inp == 1, inp == mine, bit == out, inp == th.last,
                inp != th.last, inp != ck][e.claim]:
            return False
        if e.get:
            th.last, b.bit = inp, bit
            if not extra:
                b.got |= bit << at
        if e.data:
            put = out ^ (e.data == PUTN)
            if m.nrzi:
                put = mine if put else 1 - mine
            v = [None, put, put, 0, 1, None, inp, 1 - mine][e.data]
            self.drive(th, wo, None if v is None else v ^ m.inv_out, c)
            if m.diff:
                self.drive(th, th.r[PINS] >> 5 & 31, None if v is None else 1 - v ^ m.inv_ck, c)
        if e.ck:
            self.drive(th, th.r[PINS] >> 5 & 31, None if e.ck == 3 else (e.ck == 2) ^ m.inv_ck, c)
        b.at += 1
        if b.at == len(b.events):
            b.at = 0
            self.round(th, b, out if b.puts else b.bit, extra)
        return True

    def round(self, th, b, bit, extra):
        """every round moves one bit, unless that bit was stuffed"""
        m = th.mode
        if m.stuff and (b.puts or b.gets):
            if m.same:
                th.count = th.count + 1 if bit == th.prior and not extra else 1
                th.prior = bit
            else:
                th.count = th.count + 1 if bit and not extra else 0
        if not extra:
            b.round += 1
        due = m.stuff and th.count >= m.stuff and (b.puts or b.gets or "endless burst" in self.quirks)
        if b.round < b.n or due:
            return              # a last bit may still need a stuffed one
        if b.gets:
            th.word = b.word >> b.n << b.n | b.got
        b.round = b.got = 0
        if b.stream and b.puts and th.out is not None:
            b.word, th.out = th.out, None
        elif not b.stream or b.puts:
            th.run = None

    # ---- instructions ----
    def to_handler(self, th):
        th.run, th.failed, th.pc = None, False, th.r[H] & 511

    def read(self, th, n, c):
        if n == IO:
            v, th.word = th.word, None
            return v
        if n == T:
            return th.t - COUNT & M16
        if n == PINS:
            return self.lv & M16
        if n == STAT:
            return (th.alone << 4 | th.late << 3 | (th.run is not None) << 2
                    | (th.word is not None) << 1 | (th.out is not None))
        return {ID: th.slot, PC: th.pc, NOW: c - COUNT & M16, ZERO: 0}.get(n, th.r[n])

    def write(self, th, n, v):
        if n == IO:
            th.out, th.word = v, None       # an unread word is lost
        else:
            th.r[n] = v & {H: 0x1FF, PINS: 0x7FFF, MODE: 0x3FFF, GUARD: 0x7F}.get(n, M16)
        if n == MODE:
            th.mode = Mode(th.r[MODE])
            th.count = 0

    def stuck(self, th, sources, target):
        """io not ready, or a port setting still in use"""
        if target == IO and th.out is not None:
            return True
        if target in (P, Q, PINS, MODE, GUARD) and th.run:
            return True
        return IO in sources and th.word is None

    def address(self, th, w):
        at = (w & M16) + (th.r[Z] if w >> 16 & 1 else 0)
        return 256 + 16 * th.slot + (at & 15) if at & 512 else at & 511

    def compute(self, th, w, c):
        fn, target, a = w >> 26 & 15, w >> 21 & 15, w >> 17 & 15
        num = w >> 25 & 1
        sources = [a] + ([] if num else [w & 7])
        if fn == 12:
            target = None
        if self.stuck(th, sources, target):
            if IO in sources and th.word is None and th.failed:
                self.to_handler(th)
                return True
            return False
        if fn == 12 and self.address(th, w) >> 4 != 16 + th.slot and not th.alone:
            return False
        va = self.read(th, a, c)
        vb = w & M16 if num else va if w & 7 == a else self.read(th, w & 7, c)
        if fn == 10:
            wide, poly = vb >> 5 & 1, self.polys[vb >> 4 & 1]
            if wide or "y in crc" in self.quirks:
                state = crc(th.r[X] | th.r[Y] << 16, poly, va, vb & 15)
            else:
                state = crc(th.r[X], poly & M16, va, vb & 15)
            th.r[X] = state & M16
            if wide:
                th.r[Y] = state >> 16
        elif fn in (11, 12):
            at = self.address(th, w)
            if fn == 11:
                self.write(th, target, self.mem[at] or 0)
            else:
                self.mem[at] = va
        else:
            self.write(th, target, alu(fn, va, vb))
        th.pc += 1
        return True

    def branch(self, th, w, c):
        claim, cond, src = w >> 29 & 1, w >> 26 & 7, w >> 17 & 15
        n = (w >> 21 & 31) << 8 | w >> 9 & 255
        if self.stuck(th, [src], src if cond == 6 else None):
            if src == IO and th.word is None and th.failed:
                self.to_handler(th)
                return True
            return False
        v = self.read(th, src, c)
        yes = holds(cond, v, n)
        if cond == 6 and not claim:
            self.write(th, src, v - 1 & M16)
        if claim and not yes:
            if th.alone:
                self.to_handler(th)
            else:
                self.end(th)
            return True
        th.pc = w & 511 if yes and not claim else th.pc + 1
        return True

    def system(self, th, w, c):
        op, a, n = w >> 26 & 15, w >> 17 & 15, w & 511
        if op == 0:
            self.end(th, halted=True)
            return True
        if op in (4, 5, 6, 7, 10, 13) and not th.alone:
            return False
        if op == 1:
            return self.fork(th, n & 31)
        if op == 2:
            for x in list(th.family - {th}):
                self.end(x)
        elif op == 3 and not th.alone:
            return False
        elif op == 4:
            q = self.queues[n & 7]
            if len(q) == 16 or self.stuck(th, [a], None):
                if a == IO and th.word is None and th.failed:
                    self.to_handler(th)
                    return True
                return False
            q.append(self.read(th, a, c))
        elif op == 5:
            q, target = self.queues[n & 7], w >> 21 & 15
            if not q or self.stuck(th, [], target):
                return False
            self.write(th, target, q.pop(0))
        elif op == 6:
            self.drive(th, n & 31, [None, 0, 1, None][n >> 5 & 3], c, raw=True)
        elif op == 7:
            return self.spawn(th, n)
        elif op == 8:
            if self.stuck(th, [a], None):
                return False
            th.pc = self.read(th, a, c) & 511
            return True
        elif op == 9:
            if self.stuck(th, [], w >> 21 & 15):
                return False
            self.write(th, w >> 21 & 15, th.pc + 1)
            th.pc = n
            return True
        elif op == 10:
            self.irq = 1
        elif op == 11:
            th.run = None
        elif op == 12:
            if th.failed:
                self.to_handler(th)
                return True
            if th.run:
                return False
        elif op == 13:
            return self.record(th, n, c)
        th.pc += 1
        return True

    def do(self, th, w, c):
        if th.failed:
            self.to_handler(th)
            return True
        if th.run:
            return False
        th.run = b = Burst(w, c + max(1, self.timing() - 2))
        if th.out is not None:
            b.word, th.out = th.out, None
        th.pc += 1
        return True

    # ---- guesses ----
    def free(self, n):
        slots = [s for s in range(16) if s not in self.threads]
        return slots[:n] if len(slots) >= n else None

    def add(self, th, c):
        self.threads[th.slot] = th
        th.ready = c + self.timing()
        self.active = True

    def start(self, pc, c=None):
        """host starts a thread"""
        th = Thread(self.free(1)[0], pc)
        self.add(th, self.now if c is None else c)
        return th

    def fork(self, th, n):
        slots = self.free(n - 1)
        if slots is None:
            return False
        th.pc += 1
        th.r[X] = 0
        for i, s in enumerate(slots, 1):
            new = th.copy(s)
            new.r[X] = i
            th.family.add(new)
            self.add(new, self.now)
        return True

    def spawn(self, th, pc):
        slots = self.free(1)
        if slots is None:
            return False
        new = Thread(slots[0], pc)
        new.r, new.mode, new.t = list(th.r), th.mode, th.t
        self.add(new, self.now)
        th.pc += 1
        return True

    def end(self, th, halted=False):
        th.family.discard(th)
        del self.threads[th.slot]
        if halted:
            self.done[th.slot] = th
        self.active = True

    def lose(self, th, c):
        """a last copy goes to its handler, at once or when a stream next needs its burst"""
        stream = th.run.stream
        th.t = self.tape["at"] if th.mode.tape and self.tape else c
        th.run, th.failed = None, True
        if not stream:
            self.to_handler(th)
            th.ready = c + self.timing()

    def drop(self, lost, c):
        """copies whose claim failed on this clock"""
        lost = sorted(lost, key=lambda th: th.slot)
        for th in lost:
            if th.family <= set(lost) and th is not min(th.family, key=lambda x: x.slot):
                continue        # ended below, by its first rival
            if th.family <= set(lost):
                for x in list(th.family - {th}):
                    self.end(x)
                    th.pending = {}
                self.lose(th, c)
            else:
                self.end(th)
            self.active = True

    # ---- time ----
    def next_clock(self):
        c = self.now + 1
        if self.active or self.tape and any(th.mode.tape for th in self.threads.values()):
            return c
        at = [self.soon[0][0]] if self.soon else []
        for th in self.threads.values():
            if not th.blocked:
                at.append(th.ready)
            b, r = th.run, th.r
            if not b:
                continue
            at.append(b.start)
            trig = b.events[b.at].trig
            if trig in (ON_P, ON_Q):
                at.append(th.t + r[P if trig == ON_P else Q] if b.moved is None else b.moved)
            elif trig == HIGH:
                at.append(self.highest(th))
            elif th.mode.limit:
                at.append(th.t + r[Q])
        at = [x for x in at if x >= c]
        return min(at) if at else None

    def tick(self, c):
        self.now, self.active, self.was = c, False, self.lv
        while self.soon and self.soon[0][0] <= c:
            _, _, what, w, v = heapq.heappop(self.soon)
            self.arrive(c, what, w, v)
        if self.tape:
            self.play(c)
        for th in self.threads.values():
            if th.pending and th.alone and self.live(th, c):
                for w, v in th.pending.items():
                    self.wire(w, v, c)
                th.pending = {}
        self.drop([th for th in self.threads.values()
                   if th.run and c >= th.run.start and not self.port(th, c)], c)
        for th in list(self.threads.values()):
            if self.threads.get(th.slot) is th and th.ready <= c:
                w = self.code[th.pc & 511]
                th.blocked = th.run and not th.run.stream or not [self.do, self.compute, self.branch, self.system][w >> 30](th, w, c)
                if not th.blocked:
                    th.ready = c + self.timing()
                    self.active = True

    def run(self, end):
        while True:
            c = self.next_clock()
            if c is None or c > end:
                break
            self.tick(c)
        self.now = end

    # ---- tape ----
    def record(self, th, n, c):
        t = self.tape
        if not n & 1:
            first = [0, 4, 8, 16][n >> 1 & 3]
            if not t or t["first"] != first:
                t = self.tape = {"first": first, "changes": [(c, self.lv >> first & 15)], "at": c,
                                 "speed": 8}
            t["mark"] = t["at"] if th.mode.tape else c
        elif not t or sum(at > t["mark"] for at, _ in t["changes"]) >= 511:
            self.to_handler(th)
            return True
        else:
            t["at"], t["speed"] = t["mark"], 1 << (n >> 1 & 7)
        if th.mode.tape:
            th.t = t["at"]
        self.hear()
        th.pc += 1
        return True

    def holds_time(self, th):
        """a listener that computes, has a word to read or finds its queue full stops tape time"""
        w = self.code[th.pc & 511]
        full = w >> 26 == 0b110100 and len(self.queues[w & 7]) == 16
        return th.mode.tape and (not th.blocked or full or th.word is not None)

    def hear(self):
        """levels on tape0 to tape3 at this point of play"""
        t = self.tape
        lv = [v for at, v in t["changes"] if at <= t["at"]][-1]
        for i in range(4):
            if (self.lv >> 20 + i & 1) != lv >> i & 1:
                self.lv ^= 1 << 20 + i
                self.since[20 + i] = t["at"]

    def play(self, c):
        t = self.tape
        lv = self.lv >> t["first"] & 15
        if lv != t["changes"][-1][1]:
            t["changes"].append((c, lv))
        self.step = 0
        if any(self.holds_time(th) for th in self.threads.values()):
            return
        self.step = min(t["speed"], c - t["at"])
        t["at"] += self.step
        self.hear()

    def live(self, th, c):
        """pin changes wait until play reaches real time"""
        return not th.mode.tape or not self.tape or self.tape["at"] == c
