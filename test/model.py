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
SEE = 3         # clocks from pad change to a level inside
PAD = 1         # clocks from an event to its pad change
NET = 1         # clocks from an event to a net level inside
NONE = 31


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
        return a << b & M16 if b < 16 else 0
    if fn == 7:
        return a >> b if b < 16 else 0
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
        self.start = start      # first clock an event may fire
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

    def __init__(self, code, data=None, polys=(0, 0), timing=None):
        self.code = list(code) + [3 << 30] * (512 - len(code))
        self.mem = [None] * 512
        for k, v in (data or {}).items():
            self.mem[k] = v
        self.polys = polys
        self.timing = timing or Timing()
        self.queues = [[] for _ in range(8)]
        self.threads = {}
        self.done = {}          # threads that ended, by slot
        self.now = 0
        self.irq = 0
        self.seq = 0
        self.soon = []          # changes on their way, by clock
        self.outside = 0xFFFF   # levels driven from outside, uio then ui
        self.wires = {w: 0 for w in range(8, 14)} | {w: None for w in (*range(8), *range(16, 20))}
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

    def drive(self, th, w, v, c):
        if w == NONE:
            return
        if th.mode.od and v == 1:
            v = None
        if th.alone and self.live(th, c):
            self.wire(w, v, c)
            th.pending.pop(w, None)
        else:
            th.pending[w] = v
        th.held[w] = v

    # ---- bursts ----
    def port(self, th, c):
        """run a burst for one clock, False is a failed claim"""
        b, m, r = th.run, th.mode, th.r
        now = self.tape["at"] if m.tape and self.tape else c
        step = self.step if m.tape else 1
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
            if not ck or now < self.since[wk] + r[P]:
                return True
        elif trig in (RISE, FALL, EDGE):
            if e.claim == ISSAME and old != th.last:
                return False
            if ck == ck_old or trig != EDGE and ck != (trig == RISE):
                return not (m.limit and now >= th.t + r[Q])
            inp = old           # in is sampled one clock before an edge
        b.first, b.moved, th.t = 0, None, due
        self.active = True
        return self.fire(th, b, e, inp, ck, c)

    def fire(self, th, b, e, inp, ck, c):
        m = th.mode
        at = b.round if m.lsb else b.n - 1 - b.round
        extra = m.stuff and th.count >= m.stuff     # this round is a stuffed bit
        out = (th.prior ^ 1 if m.same else 0) if extra else b.word >> at & 1
        bit = int(inp == th.last) if m.nrzi else inp
        wo = th.r[PINS] >> 10 & 31
        mine = th.held.get(wo, self.wires.get(wo))
        mine = (1 if mine is None else mine) ^ m.inv_out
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
            if extra:
                return
        b.round += 1
        if b.round < b.n:
            return
        if b.gets:
            th.word = b.word >> b.n << b.n | b.got if b.puts else b.got
        b.round = b.got = 0
        if b.stream and b.puts and th.out is not None:
            b.word, th.out = th.out, None
        elif not b.stream or b.puts:
            th.run = None
