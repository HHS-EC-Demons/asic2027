# SPDX-License-Identifier: Apache-2.0
"""reference model of this chip, written from docs/isa.md without its rtl

time is counted in rising clock edges. instruction timing is not fixed by a manual,
so Timing picks it, and only results equal under every Timing can be held against rtl
"""

import bisect
import copy
import heapq
import random

X, Y, Z, P, Q, IO, T, H, PINS, MODE, GUARD, ID, STAT, PC, NOW, ZERO = range(16)
M16 = 0xFFFF
SEE = 2         # clocks from a pad change just after a clock edge to a level inside
PAD = 1         # clocks from an event to its pad change
LONG = 65535    # clocks without an event after which delays count from next one
COUNT = 2       # clocks from reset to a count of 0 in now
NET = 1         # clocks from an event to a net level inside
WRITE = 2       # clocks until a burst sees a register that an instruction writes beside it
NONE = 31
NEVER = 1 << 60

POLYS = 0xEDB88320, 0xA001      # polynomials after reset

# where rtl does something else than its manual, each can be turned off
QUIRKS = {
    "early high",       # a rise of ck between bursts is missed, so high counts from last event
    "get before put",   # put sends a bit that get took earlier in its round
    "t beside stream",  # t is time of next event while a stream runs
    "open drain",       # od looks at a level before inv_out or inv_ck, so high is driven
    "second half",      # a second put of a round looks again whether a stuffed bit is due
    "low net",          # inv_out or inv_ck turns a released net low
    "stuck write",      # a write of io beside a stream waits for a read, even after its stream ended
    "lost write",       # a word written to io just as another is delivered gets lost
    "idle meets fail",  # a claim that fails on a clock of idle still leads to h
    "idle before high", # idle while high waits for ck to rise counts later delays from idle plus p
}


class Timing:
    """clocks each instruction takes, drawn from lo to hi"""
    exact = False

    def __init__(self, lo=3, hi=3, seed=0):
        self.lo, self.hi = lo, hi
        self.rand = random.Random(seed)

    def next(self, slot, c):
        """clock of next instruction"""
        return c + self.rand.randint(self.lo, self.hi)

    def first(self, c):
        """clock when a burst may fire first"""
        return c + max(1, self.rand.randint(self.lo, self.hi) - 2)

    def waited(self, slot, c):
        return False

    def meet(self, th, c):
        """a thread runs its next instruction"""

    def step(self, speed):
        """tape clocks in one clock of play, where events may fire anywhere"""
        return speed if self.lo == self.hi else self.rand.randint(speed + 1 >> 1, speed)


class Mixed(Timing):
    """each slot has a speed of its own"""

    def __init__(self, lo, hi, seed):
        super().__init__(lo, hi, seed)
        self.speed = [sorted(self.rand.randint(lo, hi) for _ in range(2)) for _ in range(16)]

    def next(self, slot, c):
        return c + self.rand.randint(*self.speed[slot])


class Heard(Timing):
    """instructions another chip issued, as slot, clock, whether it had to wait and its address"""
    exact = True

    def __init__(self, rows):
        super().__init__()
        self.at = [[] for _ in range(16)]
        self.wait = set()
        self.path = {}          # address by slot and clock, until a model gets there
        self.apart = {}         # slot to clock, address there and address in model
        for slot, c, wait, pc in sorted(rows):
            self.at[slot].append(c)
            self.path[slot, c] = pc
            if wait:
                self.wait.add((slot, c))

    def next(self, slot, c):
        i = bisect.bisect_right(self.at[slot], c)
        return self.at[slot][i] if i < len(self.at[slot]) else NEVER

    def first(self, c):
        return c + 1

    def waited(self, slot, c):
        return (slot, c) in self.wait

    def meet(self, th, c):
        pc = self.path.pop((th.slot, c))
        if pc != th.pc & 511:
            self.apart.setdefault(th.slot, (c, pc, th.pc & 511))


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
        self.puts = any(e.data in (PUT, PUTN) for e in self.events)
        self.gets = any(e.get for e in self.events)
        self.start = self.armed = start     # first clock an event may fire, and current event
        self.at = self.round = self.word = self.got = 0
        # a round moves one bit, at its first event that puts, or else gets
        self.counter = next((i for i, e in enumerate(self.events)
                             if (e.data in (PUT, PUTN) if self.puts else e.get)), None)
        self.extra = False      # bit of this round was stuffed
        self.bit = None         # bit sent in this round
        self.due = 0            # time of current event, for triggers that count

    def take(self, th):
        """next word, a bit that sync skips keeps its old value"""
        self.word, th.out = th.out or 0, None
        self.got = self.word & (1 << self.n) - 1


class Thread:
    def __init__(self, slot, pc):
        self.slot, self.pc = slot, pc
        self.r = [0] * 16
        self.mode = Mode(0)
        self.t = self.late = 0
        self.stale = False      # last event is too long ago to count from
        self.run = None
        self.failed = False     # a burst failed and h is still to be taken
        self.out = self.word = None     # waiting to go out, and delivered
        self.given = 0          # clock of last delivery
        self.missed = 0, None   # clock when a word was lost, and that word
        self.last = 0           # level at last get
        self.count = self.prior = 0     # bits counted for stuffing
        self.pending = {}
        self.level = 0          # last level driven on out
        self.family = {self}
        self.ready = 0
        self.blocked = False
        self.lone = True        # alone as this clock began

    @property
    def alone(self):
        return len(self.family) == 1

    def copy(self, slot):
        th = copy.copy(self)
        th.slot, th.r, th.run = slot, list(self.r), copy.copy(self.run)
        th.pending = dict(self.pending)
        return th


class Model:
    """whole chip, with pads of an outside world where any low wins on uio"""

    def __init__(self, code, data=None, polys=POLYS, timing=None, quirks=QUIRKS):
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
        self.lv = self.was = 0xFFFFFFFF     # levels seen inside, now and one clock ago
        self.since = [-1 << 20] * 32    # clock of last change seen
        self.trace = {}         # pad changes, wire to list of clock and level, None is released
        self.tape = None
        self.heard = 0, False   # how far tape time is from real time in a replay, and if it plays
        self.odd = []           # tape moves in a replay which recorded pins do not allow
        self.refuted = set()    # copies whose claim instruction failed on this clock
        self.before = 0         # clock of last tick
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
        if what == "register":
            if w[1] != IO or w[0].given != c - 1 or "lost write" not in self.quirks:
                self.put(*w, v)
            self.active = True
            return
        if what == "see":
            if self.lv >> w & 1 != v:
                self.lv ^= 1 << w
                self.since[w] = c
                self.active = True
            return
        if what == "tape":
            return self.follow(c, *v)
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
            v = 1               # an output only pin goes high
        self.later(c + PAD, "out", w, v)

    def drive(self, th, w, v, c, inv=0, od=0):
        if w == NONE:
            return
        if v is not None:
            high = v if "open drain" in self.quirks else v ^ inv
            v = None if od and high else v ^ inv
        if v is None and w >= 16 and "low net" in self.quirks:
            v = 1 ^ inv
        if self.lone(th) and self.live(th, c):
            self.wire(w, v, c)
            th.pending.pop(w, None)
        else:
            th.pending[w] = v

    # ---- bursts ----
    def clock(self, th, c):
        if th.mode.tape and self.timing.exact:
            return c + self.heard[0]
        return self.tape["at"] if th.mode.tape and self.tape else c

    def age(self, th, c):
        """a long wait between bursts is remembered until next event"""
        if not th.run and self.clock(th, c) - th.t >= LONG:
            th.stale = True

    def arm(self, th):
        """an event starts to wait, its delay is taken now"""
        b, r = th.run, th.r
        trig = AT_ONCE if b.first else b.events[b.at].trig
        edge = trig in (RISE, FALL, EDGE)
        b.due = th.t + (r[P] if trig in (ON_P, HIGH) else r[Q] if trig == ON_Q or edge and th.mode.limit else 0)

    def highest(self, th):
        """when ck will have been high for long enough"""
        since = self.since[th.r[PINS] >> 5 & 31]
        full = since - 1 + th.r[P]
        if since > th.run.armed:
            return full
        return th.run.due if "early high" in self.quirks else max(full, th.run.due)

    def port(self, th, c):
        """run a burst for one clock, False is a failed claim"""
        b, m, r = th.run, th.mode, th.r
        now, stale = self.clock(th, c), th.stale
        wi, wk = r[PINS] & 31, r[PINS] >> 5 & 31
        inp, old = (self.lv >> wi & 1) ^ m.inv_in, (self.was >> wi & 1) ^ m.inv_in
        ck, ck_old = (self.lv >> wk & 1) ^ m.inv_ck, (self.was >> wk & 1) ^ m.inv_ck
        e = b.events[b.at]
        trig = AT_ONCE if b.first else e.trig
        timed, edge = trig in (ON_P, ON_Q), trig in (RISE, FALL, EDGE)
        due = b.due if timed or edge else self.highest(th) if trig == HIGH else now
        fires = overdue = now >= due or stale       # nothing to count from after a long wait
        if trig == HIGH:
            fires = fires and ck
        if edge:
            fires = ck != ck_old and (trig == EDGE or ck == (trig == RISE))
        over = edge and m.limit and overdue and not fires
        at = due if (fires and not edge or over) and not stale else now
        gone = r[GUARD] & 64 and (self.lv >> (r[GUARD] & 31) & 1) == r[GUARD] >> 5 & 1
        moved = edge and e.claim == ISSAME and old != th.last
        if gone or over or moved:
            th.t, th.stale = at, False
            return False
        if not fires:
            if timed and m.sync and ck != ck_old:
                b.due, b.at = now + r[Q], len(b.events) - 1
                self.active = True
            if trig == HIGH and not ck:
                th.stale = False
            return True
        th.t, th.stale = at, False
        b.first, b.armed = 0, c + 1
        self.active = True
        # in is sampled one clock before an edge
        if not self.fire(th, b, e, old if edge else inp, ck, c):
            return False
        if timed and (now > due or stale) and not m.tape:
            th.late = 1
        return True

    def fire(self, th, b, e, inp, ck, c):
        m = th.mode
        at = (b.round if m.lsb else b.n - 1 - b.round) & 15
        data, stuffed = b.word >> at & 1, th.prior ^ 1 if m.same else 0
        owed, counts = bool(m.stuff and th.count >= m.stuff), b.at == b.counter
        if counts:
            b.extra = owed
        if counts or b.bit is None or "second half" in self.quirks:
            b.bit = stuffed if owed else data
        out = b.bit             # same for a whole round
        bit = int(inp == th.last) if m.nrzi else inp
        wo = th.r[PINS] >> 10 & 31
        mine = th.level ^ m.inv_out
        if counts and b.extra and not b.puts and bit != stuffed:
            return False
        if not [True, inp == 0, inp == 1, inp == mine, bit == data, inp == th.last,
                inp != th.last, inp != ck][e.claim]:
            return False
        if e.get:
            th.last = inp
            if not b.extra and b.round < b.n:       # a last round may only hold a stuffed bit
                b.got = b.got & ~(1 << at) | bit << at
                if "get before put" in self.quirks:
                    b.word = b.word & ~(1 << at) | bit << at
        if e.data:
            put = out ^ (e.data == PUTN)
            if m.nrzi:
                put = mine if put else 1 - mine
            v = [None, put, put, 0, 1, None, inp, 1 - mine][e.data]
            th.level = (1 if v is None else v) ^ m.inv_out
            self.drive(th, wo, v, c, m.inv_out, m.od)
        if e.ck or e.data and m.diff:
            v = [None if v is None else 1 - v, 0, 1, None][e.ck] if m.diff and e.data else [0, 0, 1, None][e.ck]
            self.drive(th, th.r[PINS] >> 5 & 31, v, c, m.inv_ck, m.od)
        if counts and m.stuff:
            bit = out if b.puts else bit
            if m.same:
                th.count = th.count + 1 if bit == th.prior and not b.extra else 1
            else:
                th.count = th.count + 1 if bit and not b.extra else 0
            th.prior = bit
        b.at += 1
        if b.at == len(b.events):
            b.at = 0
            self.round(th, b)
        if th.run:
            self.arm(th)
        return True

    def round(self, th, b):
        """every round moves one bit, unless that bit was stuffed"""
        m = th.mode
        b.round += not b.extra
        b.extra, b.bit = False, None
        due = m.stuff and th.count >= m.stuff and b.counter is not None
        if b.round < b.n or due:
            return              # a last bit may still need a stuffed one
        if b.gets:
            if th.word is not None:
                th.late = 1             # nobody read last word
                th.missed = self.now, th.word
            th.given = self.now
            th.word = b.word >> b.n << b.n | b.got
        if not b.stream or b.puts and th.out is None:
            th.run = None
            return
        b.round = 0
        if not b.puts:
            th.out = None               # io is one register
        b.take(th)

    # ---- instructions ----
    def to_handler(self, th):
        th.failed, th.pc = False, th.r[H] & 511

    def read(self, th, n, c):
        if n == IO:
            v, th.word = th.word, None
            # a read that starts just before another word gets there
            return th.missed[1] if self.timing.exact and th.missed[0] == c - 1 else v
        if n == T:
            ahead = th.run and "t beside stream" in self.quirks
            return (th.run.due if ahead else th.t) - COUNT & M16
        if n == PINS:
            return (self.was if self.timing.exact else self.lv) & M16
        if n == STAT:
            return (th.alone << 4 | th.late << 3 | (th.run is not None) << 2
                    | (th.word is not None) << 1 | (th.out is not None))
        return {ID: th.slot, PC: th.pc, NOW: c - COUNT - self.timing.exact & M16, ZERO: 0}.get(n, th.r[n])

    def write(self, th, n, v):
        if self.timing.exact:
            self.later(self.now + WRITE, "register", (th, n), v)
        else:
            self.put(th, n, v)

    def put(self, th, n, v):
        if n == IO:
            th.out, th.word = v, None       # an unread word is lost
        else:
            if n == MODE:
                self.age(th, self.now)  # in time of its old mode
            th.r[n] = v & {H: 0x1FF, PINS: 0x7FFF, MODE: 0x3FFF, GUARD: 0x7F}.get(n, M16)
        if n == MODE:
            th.mode = Mode(th.r[MODE])
            th.count = 0

    def waits(self, th, w):
        """whether an instruction has to wait"""
        kind, op, target, a = w >> 30, w >> 26 & 15, w >> 21 & 15, w >> 17 & 15
        if th.run and not th.run.stream:
            return True
        if kind == 0:
            return th.run is not None
        compute = kind == 1
        reads = a == IO and (compute or kind == 2 or op in (4, 8)) or (
            compute and not w >> 25 & 1 and w & 7 == IO)
        if reads and th.word is None:
            return not th.failed
        writes = target if compute and op != 12 or kind == 3 and op in (5, 9) else (
            a if kind == 2 and op & 7 == 6 else None)
        if writes == IO and not reads:
            unread = th.word is not None and (th.run or th.blocked) and "stuck write" in self.quirks
            if th.out is not None or unread:
                return True
        if compute:
            return op == 12 and self.address(th, w) >> 4 != 16 + th.slot and not th.alone
        if kind == 2:
            return False
        q = self.queues[w & 7]
        return (op in (3, 4, 5, 6, 7, 10, 13) and not th.alone or op == 4 and len(q) == 16
                or op == 5 and not q or op in (1, 7, 12) and th.run is not None
                or op in (1, 7) and self.free((w & 31) - 1 if op == 1 else 1) is None)

    def misses(self, th, w):
        """a failed stream shows at do, sync, a write of io, or a read with no word left"""
        kind, op = w >> 30, w >> 26 & 15
        if kind == 0 or kind == 3 and op == 12:
            return True
        reads = w >> 17 & 15 == IO and (kind in (1, 2) or op in (4, 8)) or (
            kind == 1 and not w >> 25 & 1 and w & 7 == IO)
        writes = kind == 1 and w >> 26 & 15 != 12 or kind == 3 and op in (5, 9)
        return reads and th.word is None or writes and w >> 21 & 15 == IO

    def address(self, th, w):
        at = (w & M16) + (th.r[Z] if w >> 16 & 1 else 0)
        return 256 + 16 * th.slot + (at & 15) if at & 512 else at & 511

    def compute(self, th, w, c):
        fn, target, a = w >> 26 & 15, w >> 21 & 15, w >> 17 & 15
        num = w >> 25 & 1
        va = self.read(th, a, c)
        vb = w & M16 if num else va if w & 7 == a else self.read(th, w & 7, c)
        if fn == 10:
            wide, poly = vb >> 5 & 1, self.polys[vb >> 4 & 1]
            state = crc(th.r[X] | (th.r[Y] << 16 if wide else 0), poly, va, vb & 15)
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

    def branch(self, th, w, c):
        claim, cond, src = w >> 29 & 1, w >> 26 & 7, w >> 17 & 15
        n = (w >> 21 & 31) << 8 | w >> 9 & 255
        v = self.read(th, src, c)
        yes = holds(cond, v, n)
        if cond == 6 and not claim:
            self.write(th, src, v - 1 & M16)
        if claim and not yes:
            if self.timing.exact:
                self.refuted.add(th)
            elif th.alone:
                self.to_handler(th)
            else:
                self.end(th)
            return
        th.pc = w & 511 if yes and not claim else th.pc + 1

    def system(self, th, w, c):
        op, a, target, n = w >> 26 & 15, w >> 17 & 15, w >> 21 & 15, w & 511
        if op == 0:
            return self.end(th, halted=True)
        if op == 8:
            th.pc = self.read(th, a, c) & 511
            return
        if op == 13:
            return self.record(th, n, c)
        th.pc += 1
        if op == 1:
            self.fork(th, n & 31)
        elif op == 2:
            for x in list(th.family - {th}):
                self.end(x)
        elif op == 4:
            self.queues[n & 7].append(self.read(th, a, c))
        elif op == 5:
            self.write(th, target, self.queues[n & 7].pop(0))
        elif op == 6:
            self.drive(th, n & 31, [None, 0, 1, None][n >> 5 & 3], c)
        elif op == 7:
            self.spawn(th, n)
        elif op == 9:
            self.write(th, target, th.pc)
            th.pc = n
        elif op == 10:
            self.irq = 1
        elif op == 11:
            failed = bool(th.run and self.timing.exact and self.last_event(th, c))
            if th.run:
                th.t = self.running(th, c)
            th.run, th.failed, th.out, th.word = None, failed, None, None

    def running(self, th, c):
        """time of last event and any delay that runs already"""
        b, wire = th.run, th.r[PINS] >> 5 & 31
        if b.first or b.events[b.at].trig != HIGH:
            return b.due
        if (self.lv >> wire & 1) ^ th.mode.inv_ck:
            return self.highest(th)
        return self.clock(th, c) + th.r[P] if "idle before high" in self.quirks else th.t

    def last_event(self, th, c):
        """an event on a clock of idle still drives wires, returns whether its claim failed"""
        old = th.last, th.count, th.prior
        failed = not self.port(th, c)
        th.last, th.count, th.prior = old
        if failed:
            th.run = None
        return failed and "idle meets fail" in self.quirks

    def do(self, th, w, c):
        self.age(th, c)
        th.run = b = Burst(w, self.timing.first(c))
        b.take(th)
        self.arm(th)
        th.pc += 1

    # ---- guesses ----
    def free(self, n):
        slots = [s for s in range(16) if s not in self.threads]
        return slots[:n] if len(slots) >= n else None

    def add(self, th, c):
        self.threads[th.slot] = th
        th.ready = self.timing.next(th.slot, c)
        self.active = True

    def start(self, pc, c=None):
        """host starts a thread"""
        th = Thread(self.free(1)[0], pc)
        self.add(th, self.now if c is None else c)
        return th

    def fork(self, th, n):
        th.r[X] = 0
        for i, s in enumerate(self.free(n - 1), 1):
            new = th.copy(s)
            new.r[X], new.late, new.failed = i, 0, False
            th.family.add(new)
            self.add(new, self.now)

    def spawn(self, th, pc):
        """a new thread starts with everything but late"""
        new = th.copy(self.free(1)[0])
        new.pc, new.late, new.failed, new.family = pc, 0, False, {new}
        self.add(new, self.now)

    def end(self, th, halted=False):
        th.family.discard(th)
        del self.threads[th.slot]
        self.done.pop(th.slot, None)
        if halted:
            self.done[th.slot] = th
        self.active = True

    def lose(self, th, c):
        """a last copy goes to its handler, at once or when a stream next needs its burst"""
        stream = th.run.stream
        th.run, th.failed, th.blocked = None, True, False
        if not stream:
            self.to_handler(th)
            th.ready = self.timing.next(th.slot, c)

    def lone(self, th):
        return th.lone if self.timing.exact else th.alone

    def drop(self, lost, c):
        """copies whose claim failed on this clock, in a burst or in an instruction"""
        gone = lost | self.refuted
        for th in sorted(gone, key=lambda th: th.slot):
            if th.family <= gone and th is not min(th.family, key=lambda x: x.slot):
                continue        # ended below, by its first rival
            if th.family <= gone:
                rivals = th.family - {th}
                for x in rivals:
                    self.end(x)
                if rivals or not self.lone(th):
                    th.pending = {}
                if th in lost:
                    self.lose(th, c)
                if th in self.refuted:
                    self.to_handler(th)
            else:
                self.end(th)
            self.active = True
        self.refuted = set()

    # ---- time ----
    def next_clock(self):
        c = self.now + 1
        lags = self.timing.exact or self.tape and self.tape["at"] != self.now
        if self.active or lags and any(th.mode.tape for th in self.threads.values()):
            return c
        at = [self.soon[0][0]] if self.soon else []
        for th in self.threads.values():
            at.append(th.ready)
            b = th.run
            if not b:
                continue
            at.append(b.start)
            trig = b.events[b.at].trig
            if trig in (ON_P, ON_Q):
                at.append(b.due)
            elif trig == HIGH:
                at.append(self.highest(th))
            elif th.mode.limit:
                at.append(b.due)
        at = [x for x in at if x >= c]
        return min(at) if at else None

    def tick(self, c):
        self.before, self.now, self.active, self.was = self.now, c, False, self.lv
        while self.soon and self.soon[0][0] <= c:
            _, _, what, w, v = heapq.heappop(self.soon)
            self.arrive(c, what, w, v)
        if self.tape:
            self.play(c)
        for th in self.threads.values():
            th.lone = th.alone
            if th.pending and th.alone and self.live(th, c):
                for w, v in th.pending.items():
                    self.wire(w, v, c)
                th.pending = {}
        for step in (self.issues, self.ports) if self.timing.exact else (self.ports, self.issues):
            step(c)

    def ports(self, c):
        self.drop({th for th in self.threads.values()
                   if th.run and c >= th.run.start and not self.port(th, c)}, c)

    def issues(self, c):
        for th in list(self.threads.values()):
            if self.threads.get(th.slot) is th and th.ready <= c:
                self.issue(th, c)

    def issue(self, th, c):
        w = self.code[th.pc & 511]
        self.timing.meet(th, c)
        if self.timing.waited(th.slot, c):
            th.blocked, th.ready = True, self.timing.next(th.slot, c)
            return
        if th.failed and self.misses(th, w):
            self.to_handler(th)
        elif self.waits(th, w):
            th.blocked = True
            if self.timing.exact:
                th.ready = self.timing.next(th.slot, c)
            return
        elif th.blocked and self.timing.hi > 3:
            th.blocked, th.ready = False, self.timing.first(c)      # it takes time to notice
            return
        else:
            [self.do, self.compute, self.branch, self.system][w >> 30](th, w, c)
        th.blocked, th.ready, self.active = False, self.timing.next(th.slot, c), True

    def run(self, end):
        while True:
            c = self.next_clock()
            if c is None or c > end:
                break
            self.tick(c)
        self.now = end

    def settle(self):
        """registers written last"""
        for _, _, what, w, v in sorted(self.soon):
            if what == "register":
                self.put(*w, v)

    # ---- tape ----
    def record(self, th, n, c):
        t = self.tape
        if not n & 1:
            first = [0, 4, 8, 16][n >> 1 & 3]
            if not t or t["first"] != first:
                t = self.tape = {"first": first, "changes": [(c, self.lv >> first & 15)], "at": c,
                                 "speed": 8, "lag": -self.heard[0], "held": 0, "still": 0}
            t["mark"] = t["at"] if th.mode.tape else c
        elif not t or sum(at > t["mark"] for at, _ in t["changes"]) >= 511:
            return self.to_handler(th)
        else:
            t["at"], t["speed"] = t["mark"], 1 << (n >> 1 & 7)
            t["lag"] = t["at"] - c - self.heard[0]
        if not self.timing.exact:
            if th.mode.tape:
                th.t = t["at"]
            self.hear()
        th.pc += 1

    def holds_time(self, th):
        """a listener that computes between bursts, finds its queue full, or leaves a word of a
        stream unread stops tape time"""
        w = self.code[th.pc & 511]
        full = w >> 26 == 0b110100 and len(self.queues[w & 7]) == 16
        busy = th.run is None or th.run.stream and th.word is not None
        return th.mode.tape and (full or busy and not (th.blocked and self.waits(th, w)))

    def hear(self):
        """levels on tape0 to tape3 at this point of play"""
        t = self.tape
        self.levels([v for at, v in t["changes"] if at <= t["at"]][-1], t["at"])

    def levels(self, new, at):
        for i in range(4):
            if (self.lv >> 20 + i & 1) != new >> i & 1:
                self.lv ^= 1 << 20 + i
                self.since[20 + i] = at

    def play(self, c):
        t = self.tape
        lv = self.lv >> t["first"] & 15
        if lv != t["changes"][-1][1]:
            t["changes"].append((c, lv))
        busy = any(self.holds_time(th) for th in self.threads.values())
        if self.timing.exact:
            return self.moves(t, c, busy)
        if busy:
            return
        t["at"] = c if t["at"] == self.before else min(c, t["at"] + self.timing.step(t["speed"]))
        self.hear()

    def follow(self, c, off, levels, plays):
        """a replay is told how tape moves, and checks it against pins recorded here"""
        t, played = self.tape, self.heard[1]
        self.heard = off, plays
        self.levels(levels, c + off)
        self.active = True
        if not t:
            return
        at = c + off + t["lag"]
        ends = [k for k, _ in t["changes"][1:]] + [c]
        # a silence over 2047 clocks is rounded down to a multiple of 64
        lost = sum(64 for (k, _), end in zip(t["changes"], ends) if end - k > 2047)
        if played and not plays:
            if not -4 <= c - at <= lost + 4:
                self.odd.append(f"tape is live at {c}, {c - at} clocks behind")
            t["lag"], at = -off, c
        low, high = at - t["speed"] - 2, at + lost + 2
        if c > t["changes"][0][0] + 4 and not any(
                v == levels and k <= high and (end >= low or end == c)
                for (k, v), end in zip(t["changes"], ends)):
            self.odd.append(f"tape levels {levels:04b} at {c} were not there at {at}")

    def moves(self, t, c, busy):
        """tape has to stop for a busy listener, and may not rest or hurry otherwise"""
        before, t["at"] = t["at"], c + self.heard[0] + t["lag"]
        moved = t["at"] - before
        t["held"] = t["held"] + 1 if busy else 0
        t["still"] = 0 if busy or moved else t["still"] + 1
        if t["held"] > 4 and moved:
            self.odd.append(f"tape moves by {moved} at {c} beside a busy listener")
        if t["still"] > 12:
            self.odd.append(f"tape rests at {c}")
        if self.heard[1] and moved > t["speed"] * (c - self.before):
            self.odd.append(f"tape moves by {moved} at {c}, over its speed")

    def live(self, th, c):
        """pin changes wait until play reaches real time"""
        if self.timing.exact:
            return not (th.mode.tape and self.heard[1])
        return not th.mode.tape or not self.tape or self.tape["at"] == c
