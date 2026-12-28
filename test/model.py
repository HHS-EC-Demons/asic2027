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
LONG = 65534    # a thread counts this many clocks since its last event and no more
COUNT = 2       # clocks from reset to a count of 0 in now
NET = 1         # clocks from an event to a net level inside
WRITE = 2       # clocks until a burst sees a register that an instruction writes beside it
CK, OUT = 5, 10     # where pins holds these wires
SLOTS = 14      # threads
NEVER = 1 << 60

POLYS = 0xEDB88320, 0xA001      # polynomials after reset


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
        self.start = start      # first clock an event may fire
        self.at = self.round = self.word = self.got = 0
        # a round moves one bit, at its first event that puts, or else gets
        self.counter = next((i for i, e in enumerate(self.events)
                             if (e.data in (PUT, PUTN) if self.puts else e.get)), None)
        self.extra = False      # bit of this round was stuffed
        self.due = 0            # time of current event, for triggers that count

    def take(self, th):
        """next word, a bit that sync skips keeps its old value"""
        self.word, th.out = th.out or 0, None
        self.got = self.word & (1 << self.n) - 1


class Thread:
    def __init__(self, slot, pc):
        self.slot, self.pc = slot, pc
        self.r = [0] * 16
        self.r[PINS] = 0x7FFF   # no wire yet
        self.mode = Mode(0)
        self.t = self.late = 0
        self.run = None
        self.failed = False     # a burst failed and h is still to be taken
        self.out = self.word = None     # waiting to go out, and delivered
        self.given = 0          # clock of last delivery
        self.unread = 0         # clock since when a delivered word is there
        self.missed = 0, None   # clock when a word was lost, and that word
        self.last = 0           # level at last get
        self.count = self.prior = 0     # bits counted for stuffing
        self.pending = {}       # levels that wait until it is alone, by OUT or CK
        self.level = self.wired = 0     # last level driven on out, and last one a wire got
        self.family = {self}
        self.ready = 0
        self.blocked = False
        self.held_up = False    # a fork blocked by copies on their way
        self.lone, self.turned = True, 0    # alone as this clock began, and when this changed
        self.swap = 0, None     # clock of new wires or mode, and in and ck through old ones just before
        self.past = 0, None, None       # clock of a burst, and what t and stat gave as this clock began
        self.issued = False     # its registers have arrived
        self.holds = 0          # clocks since it began to stop tape time
        self.looked = -1        # last clock when a burst saw its wires
        self.woke = 0           # clock when real time came for a blocked pin
        self.tries = 0          # how often in a row an instruction had to wait for no known reason
        self.rest = None        # a burst that ended at idle
        self.went = -1          # clock when older pin changes went out

    @property
    def alone(self):
        return len(self.family) == 1

    def copy(self, slot):
        th = copy.copy(self)
        th.slot, th.r, th.run, th.issued, th.holds = slot, list(self.r), copy.copy(self.run), False, 0
        th.blocked, th.woke, th.tries = False, 0, 0
        th.pending = dict(self.pending)
        return th


class Queue:
    """up to 16 words, which others may change in shared memory"""

    def __init__(self, mem, at):
        self.mem, self.at, self.first, self.count = mem, at, 0, 0

    def __len__(self):
        return self.count

    def __iter__(self):
        return (self.mem[self.at + (self.first + i) % 16] for i in range(self.count))

    def push(self, v):
        self.mem[self.at + (self.first + self.count) % 16] = v
        self.count += 1

    def pull(self):
        v = next(iter(self))
        self.first, self.count = self.first + 1, self.count - 1
        return v


class Model:
    """whole chip, with pads of an outside world where any low wins on uio"""

    def __init__(self, code, data=None, polys=POLYS, timing=None):
        self.code = list(code) + [3 << 30] * (512 - len(code))
        self.mem = [None] * 512
        for k, v in (data or {}).items():
            self.mem[k] = v
        self.polys = polys
        self.timing = timing or Timing()
        self.queues = [Queue(self.mem, 128 + 16 * q) for q in range(8)]
        self.threads = {}
        self.done = {}          # threads that ended, by slot
        self.now = 0
        self.irq = 0
        self.seq = 0
        self.soon = []          # changes on their way, by clock
        self.outside = 0xFFFF   # levels driven from outside, uio then ui
        self.wires = {w: 1 for w in range(8, 14)} | {w: None for w in (*range(8), *range(16, 20))}
        self.lv = self.was = 0xFFFFFFFF     # levels seen inside, now and one clock ago
        self.drove = {}         # clock and writers of each wire's last change
        self.trace = {}         # pad changes, wire to list of clock and level, None is released
        self.tape = None
        self.heard = 0, False   # how far tape time is from real time in a replay, and if it plays
        self.step = 0, self.lv, False, False    # clock after a last step of tape, levels before,
                                # if it took over one clock, and if it got to other wires
        self.told = 0, False    # tape time and whether it plays, one tick ago
        self.rewound = None     # clock of a rewind, and levels just before its moment if nobody saw these change
        self.fresh = None       # clock of a mark that picked other wires
        self.moving = []        # bursts at a high that is still low, so their delay starts on each clock again
        self.odd = []           # tape moves in a replay which recorded pins do not allow
        self.refuted = set()    # copies whose claim instruction failed on this clock
        self.quits = set()      # copies whose burst failed on a clock of idle or halt
        self.cuts, self.halts = set(), set()    # threads which cut rivals or halt on this clock
        self.before = 0         # clock of last tick
        self.active = True
        self.asked = []         # requests of a host on this clock
        self.sent = -99         # clock of a last fork or spawn, whose copies need 10 more
        self.looks = []         # registers a host reads on this clock
        self.answers = {}       # what a host reads, by clock of its request
        self.ended = {}         # threads that ended, a next one in same slot finds these registers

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
            th, n = w
            if n == IO and (th.given == c - 1 or th.given == c - 2 and th.word is not None):
                th.late = 1         # a word came on its way, so one of both is lost
            if n != IO or th.given != c - 1:
                self.put(th, n, v)
            self.active = True
            return
        if what == "see":
            if self.lv >> w & 1 != v:
                self.lv ^= 1 << w
                self.active = True
            return
        if what == "tape":
            return self.follow(c, *v)
        if what == "host":
            return self.asked.append(v)
        if what == "look":
            return self.looks.append(v)
        if what == "code":
            at, high, half = w >> 1, w & 1, v
            self.code[at] = self.code[at] & 0xFFFF << 16 * (not high) | half << 16 * high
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

    def wire(self, w, v, c, who, below=1):
        """drive a wire low or high, or release it with None"""
        if w > 19:
            return              # tape wires have no output
        # several on one clock combine by or, though docs promise nothing, and a released one has a level too
        at, by = self.drove.get(w, (c, {}))
        self.drove[w] = c, by = c, {**(by if at == c else {}), who: (below if v is None else v, v is not None)}
        v = max(x for x, _ in by.values()) if any(on for _, on in by.values()) else None
        if w >= 16:
            self.later(c + NET, "see", w, 1 if v is None else v)
        elif w >= 8 and v is None:
            v = 1               # an output only pin goes high
        self.later(c + PAD, "out", w, v)

    def drive(self, th, shift, v, c, inv=0, od=0, below=1):
        """out or ck of a thread, found by its place in pins, and a released one has a level below"""
        if v is None:
            below ^= inv
        else:
            v, below = v ^ inv, 1
            if od and v:
                v = None
        th.pending[shift] = v, below
        if self.lone(th) and self.live(th, c):
            self.apply(th, c)

    def apply(self, th, c):
        """pending levels go to wires of this moment"""
        for shift, (v, below) in th.pending.items():
            self.wire(th.r[PINS] >> shift & 31, v, c, (th.slot, shift), below)
        if OUT in th.pending:
            th.wired = th.level
        th.pending = {}

    def older(self, th, c):
        """changes from before a thread was alone go out now, and a blocked pin may run from now on"""
        if th.pending:
            th.went = c
            self.apply(th, c)
        if th.blocked and not th.woke and self.code[th.pc & 511] >> 26 == 0b110110:
            th.woke = c

    # ---- bursts ----
    def clock(self, th, c):
        if th.mode.tape and self.timing.exact:
            return c + self.heard[0]
        return self.tape["at"] + self.tape["back"] if th.mode.tape and self.tape else c

    def arm(self, th):
        """an event starts to wait, its delay is taken now"""
        b, r = th.run, th.r
        trig = AT_ONCE if b.first else b.events[b.at].trig
        edge = trig in (RISE, FALL, EDGE)
        b.due = th.t + (r[P] if trig in (ON_P, HIGH) else r[Q] if trig == ON_Q or edge and th.mode.limit else 0)
        if b.due - self.clock(th, self.now) > (1 << 16) + 1:
            b.due -= 1 << 17        # delays of 65536 clocks in all look overdue

    def sees(self, th, lv):
        """in and ck of a thread"""
        pins, m = th.r[PINS], th.mode
        return (lv >> (pins & 31) & 1) ^ m.inv_in, (lv >> (pins >> 5 & 31) & 1) ^ m.inv_ck

    def saw(self, th, c):
        """in and ck one clock ago, but a change on tape lasts until a burst has looked at it"""
        # so a new wire or mode beside a burst may look like an edge
        old = th.swap[1] if th.swap[0] == c else self.sees(th, self.was)
        if not th.mode.tape or th.swap[0] == c:
            return old
        tape = self.sees(th, self.lv if th.looked >= self.step[0] else self.step[1])
        return [t if th.r[PINS] >> shift + 2 & 7 == 5 else o for shift, t, o in zip((0, CK), tape, old)]

    def turned(self, th, c):
        """play has got to other wires since a burst looked, so another level on ck is no edge"""
        on_tape = th.mode.tape and th.swap[0] != c and th.r[PINS] >> 7 & 7 == 5
        return on_tape and self.step[3] and th.looked < self.step[0]

    def port(self, th, c):
        """run a burst for one clock, False is a failed claim"""
        b, m, r = th.run, th.mode, th.r
        now = self.clock(th, c)
        th.past = c, b.due, self.stat(th)
        inp, ck = self.sees(th, self.lv)
        old, ck_old = self.saw(th, c)
        turned = self.turned(th, c)
        th.looked = c
        e = b.events[b.at]
        trig = AT_ONCE if b.first else e.trig
        timed, edge = trig in (ON_P, ON_Q), trig in (RISE, FALL, EDGE)
        # a step of play went past this event, which gets levels of its own time
        passed = m.tape and self.step[2] and now > b.due and (timed or trig == HIGH and ck_old)
        if passed:
            inp, ck = old, ck_old
        if trig == HIGH and not ck:
            b.due = now + r[P]          # moves on until ck is high
            self.moving.append((th, b, r[P]))
            self.active = True
        due = now if trig == AT_ONCE else b.due
        fires = overdue = now >= due
        if trig == HIGH:
            fires = fires and ck
        if edge:
            fires = ck != ck_old and not turned and (trig == EDGE or ck == (trig == RISE))
        over = edge and m.limit and overdue and (now > due or not fires)
        at = due if (fires and not edge or over) and now - due < LONG else now
        gone = r[GUARD] & 64 and (self.lv >> (r[GUARD] & 31) & 1) == r[GUARD] >> 5 & 1
        moved = edge and e.claim == ISSAME and old != th.last
        if gone or over or moved:
            th.t = at
            return False
        if not fires:
            if timed and m.sync and ck != ck_old and not turned:
                b.due, b.at = now + r[Q], len(b.events) - 1
                self.active = True
            return True
        th.t = at
        b.first = 0
        self.active = True
        if timed and now > due and not m.tape:
            th.late = 1                 # even if its claim fails
        # in is sampled one clock before an edge
        return self.fire(th, b, e, old if edge else inp, ck, c)

    def fire(self, th, b, e, inp, ck, c):
        m = th.mode
        at = (b.round if m.lsb else b.n - 1 - b.round) & 15
        data, stuffed = b.word >> at & 1, th.prior ^ 1 if m.same else 0
        owed, counts = bool(m.stuff and th.count >= m.stuff), b.at == b.counter
        if counts:
            b.extra = owed
        elif b.counter is None:
            owed = False
        elif b.at > b.counter:  # goes on with a bit moved by its first event
            owed, stuffed = b.extra, th.prior
        out = stuffed if owed else data
        bit = int(inp == th.last) if m.nrzi else inp
        mine = th.level ^ m.inv_out
        if counts and b.extra and not b.puts and bit != stuffed:
            return False
        if not [True, inp == 0, inp == 1, inp == mine, bit == out, inp == th.last,
                inp != th.last, inp != ck][e.claim]:
            return False
        if e.get:
            th.last = inp
            if not b.extra and b.round < b.n:       # a last round may only hold a stuffed bit
                b.got = b.got & ~(1 << at) | bit << at
                b.word = b.word & ~(1 << at) | bit << at    # so a later put relays it
        if e.data:
            put = out ^ (e.data == PUTN)
            if m.nrzi:
                put = mine if put else 1 - mine
            v = [None, put, put, 0, 1, None, inp, 1 - mine][e.data]
            th.level = (1 if v is None else v) ^ m.inv_out
            self.drive(th, OUT, v, c, m.inv_out, m.od)
        if e.ck or e.data and m.diff:
            v = [None if v is None else 1 - v, 0, 1, None][e.ck] if m.diff and e.data else [0, 0, 1, None][e.ck]
            self.drive(th, CK, v, c, m.inv_ck, m.od, int(not m.diff or not e.data or e.ck > 0))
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
        b.round += not b.extra and b.round < b.n     # a last round goes on until its stuffed bit moved
        b.extra = False
        due = m.stuff and th.count >= m.stuff and b.counter is not None
        if b.round < b.n or due:
            return              # a last bit may still need a stuffed one
        if b.gets:
            if th.word is None:
                th.unread = self.now
            else:
                th.late = 1             # nobody read last word
                th.missed = self.now, th.word
            th.given = self.now
            th.word = b.word >> b.n << b.n | b.got
        if not b.stream or b.puts and th.out is None:
            th.run = None
            return
        b.round = 0
        b.take(th)

    # ---- instructions ----
    def to_handler(self, th, still=False):
        th.failed, th.pc, th.blocked = still, th.r[H] & 511, False

    def refute(self, th):
        """an instruction claims something false, and a stream which failed before still shows later"""
        if self.timing.exact:
            self.refuted.add(th)
        elif th.alone:
            self.to_handler(th, th.failed)
        else:
            self.end(th)

    def read(self, th, n, c):
        if n == IO:
            v, th.word = th.word, None
            # a read that starts just before another word gets there
            return th.missed[1] if self.timing.exact and th.missed[0] == c - 1 else v
        just = self.timing.exact and th.past[0] == c - 1    # an event on this clock is not seen yet
        if n == T:
            t = th.past[1] if just else th.run.due if th.run else th.t      # beside a stream its next event
            return max(t, self.clock(th, c) - self.timing.exact - LONG) - COUNT & M16
        if n == PINS:
            return (self.was if self.timing.exact else self.lv) & M16
        if n == STAT:
            alone = th.lone != (th.turned == c) if self.timing.exact else th.alone
            return alone << 4 | (th.past[2] if just else self.stat(th))
        return {ID: th.slot, PC: th.pc, NOW: c - COUNT - self.timing.exact & M16, ZERO: 0}.get(n, th.r[n])

    def stat(self, th):
        """late, port busy, a word came, a word waits to go out"""
        return th.late << 3 | (th.run is not None) << 2 | (th.word is not None) << 1 | (th.out is not None)

    def write(self, th, n, v):
        if self.timing.exact:
            self.later(self.now + WRITE, "register", (th, n), v)
        else:
            self.put(th, n, v)

    def put(self, th, n, v):
        if n == IO:
            th.out, th.word = v, None       # an unread word is lost
        else:
            if n in (PINS, MODE):
                exact = self.timing.exact
                th.swap = self.now + (not exact), self.sees(th, self.was if exact else self.lv)
            th.r[n] = v & {H: 0x1FF, PINS: 0x7FFF, MODE: 0x3FFF, GUARD: 0x7F}.get(n, M16)
        if n == MODE:
            before = self.clock(th, self.now)
            th.mode = Mode(th.r[MODE])
            th.count = 0
            moved = self.clock(th, self.now) - before       # tape time counts from elsewhere
            th.t += moved
            if th.run:
                th.run.due += moved

    def waits(self, th, w):
        """whether an instruction has to wait"""
        kind, op = w >> 30, w >> 26 & 15
        if th.run and not th.run.stream:
            return True
        if kind == 0:
            return th.run is not None
        if self.waits_for_io(th, w):
            return not th.failed
        if kind == 1:
            return op == 12 and not w >> 9 & 1 and not th.alone
        if kind == 2:
            return False
        q = self.queues[w & 7]
        return (op in (3, 4, 5, 6, 7, 10, 13) and not th.alone or op == 4 and len(q) == 16
                or op == 5 and not q or op in (1, 7, 12) and th.run is not None
                or op == 6 and (th.went == self.now or not th.woke and not self.live(th, self.now))
                or op in (1, 7) and self.free((w & 31) - 1 if op == 1 else 1) is None)

    def io(self, w):
        """whether an instruction takes a word out of io, and whether it only puts one there"""
        kind, op = w >> 30, w >> 26 & 15
        reads = w >> 17 & 15 == IO and (kind in (1, 2) or kind == 3 and op in (4, 8)) or (
            kind == 1 and not w >> 25 & 1 and w & 7 == IO)
        counts = kind == 2 and w >> 26 & 15 == 6 and w >> 17 & 15 == IO        # dec
        return reads, counts or w >> 21 & 15 == IO and (kind == 1 and op != 12 or kind == 3 and op in (5, 9))

    def waits_for_io(self, th, w):
        """no word to take, or no room for one"""
        reads, writes = self.io(w)
        if reads:
            return th.word is None
        return writes and (th.out is not None or th.word is not None and th.run is not None)

    def misses(self, th, w):
        """a failed stream shows at do, sync, fork, spawn, a write of io, or a read with no word left"""
        reads, writes = self.io(w)
        return w >> 30 == 0 or w >> 26 in (0b111100, 0b110001, 0b110111) or reads and th.word is None or writes

    def address(self, th, w):
        """a sum wraps in its private page, or in all of memory"""
        at = (w & 511) + (th.r[Z] if w >> 16 & 1 else 0)
        return 256 + 16 * th.slot + (at & 15) if w >> 9 & 1 else at & 511

    def compute(self, th, w, c):
        fn, target, a = w >> 26 & 15, w >> 21 & 15, w >> 17 & 15
        num = w >> 25 & 1
        va = self.read(th, a, c)
        vb = w & M16 if num else va if w & 7 == a else self.read(th, w & 7, c)
        if fn == 10:
            wide, poly = vb >> 5 & 1, self.polys[vb >> 4 & 1]
            state = crc(th.r[X] | (th.r[Y] << 16 if wide else 0), poly, va, vb & 15)
            self.write(th, X, state & M16)
            if wide:
                self.write(th, Y, state >> 16)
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
            return self.refute(th)
        th.pc = w & 511 if yes and not claim else th.pc + 1

    def system(self, th, w, c):
        op, a, target, n = w >> 26 & 15, w >> 17 & 15, w >> 21 & 15, w & 511
        if op == 0:
            if not self.timing.exact:
                return self.end(th, halted=True)
            if th.run and self.last_event(th, c):
                self.quits.add(th)
            th.run = None
            return self.halts.add(th)
        if op == 8:
            th.pc = self.read(th, a, c) + n & 511
            return
        if op == 13:
            return self.record(th, n, c)
        th.pc += 1
        if op == 1:
            self.sent = c
            self.fork(th, n & 31)
        elif op == 2:
            if self.timing.exact:
                self.cuts.add(th)
            else:
                self.keep(th)
        elif op == 4:
            self.queues[n & 7].push(self.read(th, a, c))
        elif op == 5:
            self.write(th, target, self.queues[n & 7].pull())
        elif op == 6:
            self.wire(n & 31, [None, 0, 1, None][n >> 5 & 3], c, (th.slot, "pin"))
        elif op == 7:
            self.sent = c
            self.spawn(th, n)
        elif op == 9:
            self.write(th, target, th.pc)
            th.pc = n
        elif op == 10:
            self.irq = 1
        elif op == 11:
            failed = bool(th.run and self.timing.exact and self.last_event(th, c))
            if th.run:
                th.t, th.rest = th.run.due, th.run      # with any delay that runs already
            if failed:
                self.quits.add(th)      # a rival still ends, a lone thread goes on
            th.run, th.failed, th.out, th.word = None, False, None, None

    def last_event(self, th, c):
        """an event on a clock of idle or halt still acts, returns whether its claim failed"""
        failed = not self.port(th, c)
        if failed:
            th.run = None
        return failed

    def do(self, th, w, c):
        th.run = b = Burst(w, self.timing.first(c))
        b.take(th)
        self.arm(th)
        now = self.clock(th, c)
        if now - th.t >= LONG:
            b.due = now         # overdue whatever its delay, and later delays count from here
        th.pc += 1

    # ---- guesses ----
    def free(self, n):
        slots = [s for s in range(SLOTS) if s not in self.threads]
        return slots[:n] if len(slots) >= n else None

    def add(self, th, c):
        self.threads[th.slot] = th
        th.ready = self.timing.next(th.slot, c)
        self.active = True

    def start(self, pc, c=None):
        """host starts a thread"""
        slot = self.free(1)[0]
        th = Thread(slot, pc)
        if slot in self.ended:
            old = self.ended[slot]
            for n in (Y, Z, P, Q, H):       # nobody knows what a copy got that ended on its way
                th.r[n] = old.r[n] if old.issued else None
        self.add(th, self.now if c is None else c)
        return th

    def fork(self, th, n):
        self.write(th, X, 0)
        for i, s in enumerate(self.free(n - 1), 1):
            new = th.copy(s)
            new.r[X], new.late, new.failed = i, 0, False
            th.family.add(new)
            self.add(new, self.now)

    def spawn(self, th, pc):
        """a new thread starts with everything but late"""
        new = th.copy(self.free(1)[0])
        new.r[X], new.pending, new.wired = 1, {}, new.level     # as if pending levels were out
        new.pc, new.late, new.failed, new.family = pc, 0, False, {new}
        self.add(new, self.now)

    def end(self, th, halted=False):
        th.family.discard(th)
        self.ended[th.slot] = th
        del self.threads[th.slot]
        self.done.pop(th.slot, None)
        if halted:
            self.done[th.slot] = th
        self.active = True

    def lose(self, th, c):
        """a last copy goes to its handler, at once or when a stream next needs its burst"""
        stream = th.run.stream
        th.run, th.failed = None, True
        w = self.code[th.pc & 511]
        # a blocked pin stays so until a next clock finds this copy alone in real time
        th.blocked = th.blocked and (w >> 26 == 0b110110 or self.waits(th, w)) and not self.misses(th, w)
        if not stream:
            self.to_handler(th)
            th.ready = self.timing.next(th.slot, c)

    def lone(self, th):
        return th.lone if self.timing.exact else th.alone

    def keep(self, th):
        """end all rivals"""
        for x in list(th.family - {th}):
            self.end(x)

    def drop(self, lost, c):
        """copies whose claim failed on this clock, in a burst or in an instruction"""
        gone = lost | self.refuted | self.quits
        for th in self.cuts - gone:
            self.keep(th)
        gone = {th for th in gone if self.threads.get(th.slot) is th}
        for th in sorted(gone, key=lambda th: th.slot):
            if th.family <= gone and th is not min(th.family, key=lambda x: x.slot):
                continue        # ended below, by its first rival
            if th.family <= gone:
                rivals = th.family - {th}
                for x in rivals:
                    self.end(x)
                if rivals or not self.lone(th):
                    th.pending, th.level = {}, th.wired
                if th in lost:
                    self.lose(th, c)
                if th in self.refuted:
                    self.to_handler(th, th.failed and th not in lost)
            else:
                self.end(th)
            self.active = True
        for th in self.halts:
            if self.threads.get(th.slot) is th:
                self.end(th, halted=True)
        self.refuted, self.quits, self.cuts, self.halts = set(), set(), set(), set()

    # ---- host, in a replay ----
    def serve(self, c, kind, who, addr, word):
        """a request on a clock when our chip serves it, before threads act"""
        q = self.queues[who & 7]
        if kind == "start" and not self.free(1):
            self.odd.append(f"a host starts a thread at {c} without a free slot")
        elif kind == "start":
            self.start(word & 511, c).t = c + 1
        elif kind == "irq_clr":
            self.irq = 0
        elif kind == "push" and len(q) < 16:
            q.push(word)
        elif kind == "pull":
            self.answers[c] = q.pull() if q else "nothing"
        elif kind == "dmem_wr":
            self.mem[addr] = word
        elif kind == "dmem_rd":
            self.answers[c] = self.mem[addr]
        elif kind == "imem":            # an instruction leaves memory 2 clocks before it runs
            self.later(c + 3, "code", addr, word)
        elif kind == "reg" and who in self.threads:
            if addr == PC:
                self.answers[c] = self.threads[who].pc
            else:
                self.later(c + 1, "look", None, (self.threads[who], addr, c))
        self.active = True

    def look(self, c, th, addr, asked):
        """a read sees a register as this clock begins, like an instruction that runs one clock later"""
        if th.issued and self.threads.get(th.slot) is th:
            self.answers[asked] = self.lv & M16 if addr == PINS else self.read(th, addr, c + 1)

    def served(self, kind, who, addr, word):
        """these act after all threads"""
        if kind == "stop":
            for slot in range(SLOTS):
                if word >> slot & 1 and slot in self.threads:
                    self.end(self.threads[slot])
        elif kind == "poly":
            n, low = addr >> 1 & 1, 16 * (addr & 1)
            polys = list(self.polys)
            polys[n] = polys[n] & ~(0xFFFF << low) | word << low
            self.polys = tuple(polys)
            self.active = True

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
            if trig in (ON_P, ON_Q, HIGH) or th.mode.limit:
                at.append(b.due + self.now - self.clock(th, self.now))     # tape may lag behind by its jumps
        at = [x for x in at if x >= c]
        return min(at) if at else None

    def tick(self, c):
        self.before, self.now, self.active, self.was = self.now, c, False, self.lv
        registers = []          # these change after levels have moved
        while self.soon and self.soon[0][0] <= c:
            _, _, what, w, v = heapq.heappop(self.soon)
            if what == "register":
                registers.append((w, v))
            else:
                self.arrive(c, what, w, v)
        for w, v in registers:
            self.arrive(c, "register", w, v)
        if self.tape:
            self.play(c)
        elif not self.timing.exact:     # before any mark tape shows uio0 to uio3 and never stops
            self.active |= (self.lv ^ self.was) & 15 > 0
            self.step = c, self.lv, False, False
            self.levels(self.was & 15)
        if self.timing.exact:
            self.note(c)
        for th, b, p in self.moving:
            if b in (th.run, th.rest):  # this step ended at a change, so a delay starts on its last clock
                new = self.clock(th, c) - 1 + p
                th.t, b.due = new if th.run is not b else th.t, new
        self.moving = []
        for th in self.threads.values():
            if th.lone != th.alone:
                th.lone, th.turned = th.alone, c
            if th.alone and self.live(th, c):
                self.older(th, c)
        looks, self.looks = self.looks, []
        for x in looks:
            self.look(c, *x)
        asked, self.asked = self.asked, []
        for x in asked:
            self.serve(c, *x)
        for step in (self.issues, self.ports) if self.timing.exact else (self.ports, self.issues):
            step(c)
        for x in asked:
            self.served(*x)

    def ports(self, c):
        self.drop({th for th in self.threads.values()
                   if th.run and c >= th.run.start and not self.port(th, c)}, c)

    def issues(self, c):
        for th in list(self.threads.values()):
            if self.threads.get(th.slot) is th and th.ready <= c:
                self.issue(th, c)

    def issue(self, th, c):
        w = self.code[th.pc & 511]
        th.issued = True
        self.timing.meet(th, c)
        if self.timing.waited(th.slot, c):
            th.tries = 0 if self.waits(th, w) else th.tries + 1
            if th.tries == (4 if w >> 26 == 0b110110 else 100):
                self.odd.append(f"thread {th.slot} tries in vain at {c}")
            th.blocked, th.ready, th.held_up = True, self.timing.next(th.slot, c), c <= self.sent + 10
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
        th.blocked, th.woke, th.tries = False, 0, 0
        th.ready, self.active = self.timing.next(th.slot, c), True

    def run(self, end):
        while True:
            c = self.next_clock()
            if c is None or c > end:
                break
            self.tick(c)
        self.now = end

    def settle(self):
        """registers written last, and wires on a next clock"""
        for c, _, what, w, v in sorted(self.soon):
            if what == "register":
                self.put(*w, v)
            elif what == "out" and c <= self.now + PAD:
                self.arrive(c, what, w, v)

    # ---- tape ----
    def record(self, th, n, c):
        t = self.tape
        if not n & 1:
            first = [0, 4, 8, 16][n >> 1 & 3]
            fresh, new = not t or t["first"] != first, (c, self.lv >> first & 15)
            self.fresh = c if fresh else self.fresh
            if not t:
                # clocks of a listener go on after a jump, back tells how far tape is behind these
                t = self.tape = {"first": first, "changes": [new], "at": c, "back": 0, "speed": 8,
                                 "lag": -self.heard[0], "still": 0, "short": 0, "turn": c}
            elif fresh:         # play goes on through what it has of older wires
                t["first"], t["turn"] = first, c
                t["changes"] = [x for x in t["changes"] if x[0] < c] + [new]
            # one that starts a recording remembers its next clock
            t["mark"], t["cut"] = (c, int(fresh)) if fresh or not th.mode.tape else (t["at"], t["short"])
            # a change this thread has not seen yet comes again after a rewind
            new = not fresh and th.mode.tape and not th.run and th.looked < self.step[0] and not self.step[3]
            t["was"] = self.step[1] if new else None
        elif not t or bisect.bisect_left(t["changes"], (c,)) - bisect.bisect_left(t["changes"], (t["mark"] + 1,)) >= 511:
            return self.refute(th)
        else:
            t["back"] += t["at"] - t["mark"]
            t["at"], t["speed"] = t["mark"], 1 << (n >> 1 & 7)
            t["lag"], t["short"] = t["at"] - c - self.heard[0], t["cut"]
            self.rewound = c, t["was"]
        if not self.timing.exact:
            before = self.lv
            self.hear()
            if t["turn"] == t["at"] == c:
                self.step = c, before, False, True
        th.pc += 1

    def back(self, c):
        """a clock after a rewind its moment shows, and only a burst which runs already takes that for granted"""
        (at, was), self.rewound = self.rewound, None
        self.step = c, self.lv if was is None else was, False, False
        for th in self.threads.values():
            if th.looked == at:
                th.looked = c

    def note(self, c):
        """how tape moved in a replay"""
        (before, played), self.told = self.told, (c + self.heard[0], self.heard[1])
        if self.rewound:
            self.back(c)
        elif self.told[0] != before or (self.lv ^ self.was) >> 20 & 15:
            other = played and self.turns(before, self.told[0]) or self.fresh == c - 1 and not self.heard[1]
            self.step = c, self.was, played and self.told[0] - before > 1, other

    def turns(self, before, now):
        """whether a step of play in a replay got to other wires, where long silences are shorter on tape"""
        t = self.tape
        if not t:
            return False
        before, now = (x + t["lag"] + t["short"] for x in (before, now))
        i = bisect.bisect_left(t["changes"], (max(before, t["changes"][0][0] + 1),))
        if i == len(t["changes"]):
            return False
        at, gap = t["changes"][i][0], t["changes"][i][0] - t["changes"][i - 1][0]
        if now <= at - (gap % 64 if gap > 2047 else 0):
            return False
        t["short"] += at + 1 - now
        return at == t["turn"]

    def holds_time(self, th):
        """a listener that computes between bursts, finds its queue full, or leaves a word of a
        stream unread stops tape time, and so does one which can only wait for io without a burst.
        a fork without enough free slots may or may not, which gives none, and a pin needs real time"""
        w = self.code[th.pc & 511]
        if th.mode.tape and th.blocked and not th.run and w >> 26 in (0b110001, 0b110111) and (
                th.alone or w >> 26 == 0b110001):
            return th.held_up or None
        full = th.blocked and w >> 26 == 0b110100 and len(self.queues[w & 7]) == 16 and not self.waits_for_io(th, w)
        runs = th.looked == self.now - 1 or th.run and th.run.start < self.now
        busy = not runs or th.run and th.run.stream and th.word is not None and th.unread < self.now - 1
        rests = th.blocked and (not th.woke or self.now < th.woke + 2 if w >> 26 == 0b110110 else
                                self.waits(th, w) and (th.run or not self.waits_for_io(th, w)))
        return bool(th.mode.tape and (full or busy and not rests))

    def hear(self):
        """levels on tape0 to tape3 at this point of play"""
        t = self.tape
        self.levels(t["changes"][bisect.bisect_left(t["changes"], (t["at"] + 1,)) - 1][1])

    def levels(self, new):
        for i in range(4):
            if (self.lv >> 20 + i & 1) != new >> i & 1:
                self.lv ^= 1 << 20 + i

    def play(self, c):
        t = self.tape
        lv = (self.lv if self.timing.exact else self.was) >> t["first"] & 15    # tape is one clock late
        self.active |= (self.lv ^ self.was) >> t["first"] & 15 > 0
        if lv != t["changes"][-1][1]:
            t["changes"].append((c, lv))
        for th in self.threads.values():
            holds = self.holds_time(th)
            th.holds = (th.holds or 0) + 1 if holds else holds
        all_say = [th.holds for th in self.threads.values()]
        busy = max((x or 0 for x in all_say), default=0) or (None if None in all_say else 0)
        if self.timing.exact:
            return self.moves(t, c, busy)
        if self.rewound:
            return self.back(c)
        if busy:
            return
        lv, before, other = self.lv, t["at"], False
        if before == self.before:
            t["at"] = c
        else:                   # a step ends at a next change
            i = bisect.bisect_left(t["changes"], (before + 1,))
            t["at"] = min(c, before + self.timing.step(t["speed"]))
            if i < len(t["changes"]):
                at, gap = t["changes"][i][0], t["changes"][i][0] - t["changes"][i - 1][0]
                lost = gap % 64 if gap > 2047 else 0    # of a silence
                if t["at"] >= at - lost:
                    t["at"], other = at, at == t["turn"]
                    t["back"] -= at - max(before, at - lost) if lost else 0
        self.hear()
        self.step = c, lv, before != self.before and t["at"] - before > 1, other

    def follow(self, c, off, levels, plays):
        """a replay is told how tape moves, and checks it against pins recorded here"""
        t, played = self.tape, self.heard[1]
        self.heard, self.heard_at = (off, plays), c
        self.levels(levels)
        self.active = True
        if not t:
            if plays:
                self.odd.append(f"tape is behind at {c} without a recording")
            return
        at = c + off + t["lag"]
        ends = [k for k, _ in t["changes"][1:]] + [c]
        # a silence over 2047 clocks is rounded down to a multiple of 64
        lost = sum(64 for (k, _), end in zip(t["changes"], ends) if end - k > 2047)
        if played and not plays:
            behind = len(t["changes"]) - bisect.bisect_left(t["changes"], (at + 1,))
            if not -4 <= c - at <= lost + 4 and behind < 511:       # that far behind play gives up
                self.odd.append(f"tape is live at {c}, {c - at} clocks behind")
            t["lag"], t["short"], at = -off, 0, c
        low, high = at - t["speed"] - 2, at + lost + 2
        if c > t["changes"][0][0] + 4 and not any(
                v == levels and k <= high and (end >= low or end == c)
                for (k, v), end in zip(t["changes"], ends)):
            self.odd.append(f"tape levels {levels:04b} at {c} were not there at {at}")

    def moves(self, t, c, busy):
        """tape has to stop for a busy listener, and may not rest or hurry otherwise"""
        if self.heard[1] and self.heard_at < c:
            return              # nobody told how it moves on a last clock
        before, t["at"] = t["at"], c + self.heard[0] + t["lag"]
        moved = t["at"] - before
        # each change takes a clock of tape memory, which play needs too
        t["still"] = 0 if moved or busy != 0 else t["still"] + (t["changes"][-1][0] != c)
        if moved and busy and busy > 4:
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
