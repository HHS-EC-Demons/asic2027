#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells how late each burst of a program may start, without a run

A thread is ready again 3 clocks after its last turn, and then waits for at most 13 others, which formal/core_props.svh proves as
ready_after_3 and turn_within_n. So a longest path of instructions from one event to a next burst gives a bound which holds beside
any programs.
A fork takes every other clock while it copies, so beside threads which fork again and again a wait may last twice as long.

python3 tools/pace.py programs/jtag_tap.s         # how fast this program may talk, and a path which decides
python3 tools/pace.py programs/jtag_tap.s 48      # longest path to a burst on line 48
python3 tools/pace.py programs/*.s                # a table of all programs
python3 tools/pace.py programs/eight.txt          # a table of all programs in a plan of tools/join.py
"""

import collections
import os
import sys

import asm
import join

X, Y, Z, P, Q, IO, H, MODE, GUARD, ZERO = (asm.REGS[r] for r in "x y z p q io h mode guard zero".split())
KEPT = (X, Y, Z, P, Q, H, MODE, GUARD)          # registers whose values matter here
TRIGGER = {v: k for k, v in asm.TRIG.items()}
TIMED, EDGES = ("p", "q", "high"), ("rise", "fall", "edge")
ALONE, ANY, FORKS = 3, asm.SLOTS + 2, 2 * asm.SLOTS + 2     # clocks from one turn to a next one at most
MHZ = 60
UNKNOWN = "a delay from memory"     # taken for long enough
NONE = frozenset()
ON_TIME = 0, NONE
ENDLESS = 65535                                 # an event as late as this counts as one without a bound
MOST = 40                                       # values followed at one place, then a register counts as unknown
RAISES = 60                                     # a bound raised as often as this never settles


class Step:
    """one instruction, taken apart"""

    def __init__(self, w):
        self.w, self.kind, self.op = w, w >> 30, w >> 26 & 15
        self.a, self.into, self.fixed, self.v = w >> 17 & 15, w >> 21 & 15, w >> 25 & 1, w & 0xFFFF
        system = self.op if self.kind == 3 else None
        self.burst, self.sync, self.idle, self.spawns = self.kind == 0, system == 12, system == 11, system == 7
        self.held = {1: "slots", 4: "a queue", 5: "a queue", 7: "slots"}.get(system)
        store = self.kind == 1 and self.op == 12
        self.alone = system in (3, 4, 5, 6, 7, 10, 13) or store and not w >> 9 & 1      # stands still while rivals live
        self.place = (w >> 9 & 1, w & 511) if self.kind == 1 and self.op in (11, 12) and not w >> 16 & 1 else None
        touched = set()
        if self.burst:
            self.stream, self.rounds = w >> 28 & 1, (w >> 24 & 15) + 1
            events = [e for e in (w >> 12 & 4095, w & 4095) if e >> 9]
            self.steps = [TRIGGER[e >> 9] for e in events]
            self.get, self.put = any(e >> 8 & 1 for e in events), any(e >> 5 & 7 in (1, 2) for e in events)
            self.claims, self.edges = any(e & 7 for e in events), any(e >> 9 in (4, 5, 6) for e in events)
            self.first = "now" if w >> 29 & 1 or not self.steps else self.steps[0]
            first = next((t for t in [self.first] + self.steps[1:] if t != "now"), None)
            self.edge = first if first in EDGES else None       # what this burst looks for as soon as it starts
        elif self.kind == 1:
            touched = {self.a, self.into if self.op < 12 else ZERO, ZERO if self.fixed else self.v & 7}
        elif self.kind == 2:
            self.claim, self.cond, self.to = w >> 29 & 1, w >> 26 & 7, w & 511
            self.n = (w >> 21 & 31) << 8 | w >> 9 & 255
            touched = {self.a}
        else:
            touched = {self.a, self.into}
        self.io = IO in touched
        self.gives = self.into == IO and (self.kind == 1 and self.op < 12 or system == 5)       # writes io, others read it


def value(s, regs):
    """what a compute instruction gives, if all it needs is known"""
    a, b = regs.get(s.a, None if s.a != ZERO else 0), s.v if s.fixed else regs.get(s.v & 7)
    if s.op == 0:
        return b
    if s.op == 4 and s.fixed and s.v == 0:
        return a
    if a is None or b is None or s.op > 7:
        return None
    return [None, a + b, a - b, a & b, a | b, a ^ b, a << (b & 15), a >> (b & 15)][s.op] & 0xFFFF


class Pace:
    """longest paths of a program where a thread gets a turn every so many clocks

    A source is an event, as a pair of its kind and its instruction. A state is an address, a stream which runs meanwhile, and
    what is known of registers and of saved return addresses. A bound is a number of clocks, and a set of what may add to it.
    Clocks count from when an event was due, as our chip counts, or beside an outside clock with this period, from when it came."""

    def __init__(self, prog, turn=ANY, starts=(0,), period=None, lead=2):
        self.prog, self.code, self.period = prog, [Step(w) for w in prog.code], period
        self.turn, self.lead = turn, lead       # an event goes through as many stages before a first turn
        self.fork, self.born = (10, 14) if turn <= ALONE else (26 + turn, 30 + turn)
        self.guesses = any(s.kind == 3 and s.op == 1 for s in self.code)
        self.links = {s.a for s in self.code if s.kind == 3 and s.op == 8} | {H}
        self.saved = sorted({s.place for s in self.code if s.op == 11 and s.place and s.into in self.links})
        self.kept = collections.defaultdict(set)        # code addresses in each word of memory
        self.bursts, self.words, self.notes = {}, {}, set()
        self.seen, self.wide = collections.defaultdict(set), collections.defaultdict(set)
        self.bound, self.raised, self.users = {}, collections.Counter(), collections.defaultdict(set)
        self.waits = {}                                 # shortest first delay of each stream, as p or q may change behind it
        self.todo = collections.OrderedDict()
        for pc in starts:
            self.event(("start", pc), pc, None, {X: 0, MODE: 0, GUARD: 0}, (), ON_TIME)
        while self.todo:
            self.now, _ = self.todo.popitem()
            self.follow(*self.now)

    def line(self, pc):
        return self.prog.lines[pc][0]

    def state(self, pc, stream, regs, mem):
        """a place with values of registers, and a register with too many of these counts as unknown"""
        mem = dict(mem)
        key, vals = (pc, stream), tuple(regs.get(r) for r in KEPT) + tuple(mem.get(p) for p in self.saved)
        wide, seen = self.wide[key], self.seen[key]
        vals = tuple(None if i in wide else v for i, v in enumerate(vals))
        if vals not in seen and len(seen) >= MOST:
            # a way back stays known as long as anything else can go
            most = {i: len({v[i] for v in seen}) for i in range(len(vals))}
            wide.add(max(most, key=lambda i: (most[i] > 1 and i < len(KEPT) and KEPT[i] not in self.links, most[i])))
            seen.clear()
            vals = tuple(None if i in wide else v for i, v in enumerate(vals))
        seen.add(vals)
        return pc, stream, vals

    def parts(self, vals):
        return dict(zip(KEPT, vals)), tuple(zip(self.saved, vals[len(KEPT):]))

    def raise_to(self, key, clocks, more):
        """keeps a largest bound, and works through all which used an older one again"""
        was, why = self.bound.get(key, (-1, NONE))
        if clocks <= was and more <= why:
            return False
        self.raised[key] += clocks > was
        if self.raised[key] > RAISES or clocks > ENDLESS:
            clocks, more = was, more | {"lateness which adds up"}
            if more <= why:
                return False
        self.bound[key] = max(was, clocks), why | more
        for user in self.users[key]:
            self.todo[user] = None
        return True

    def look(self, key):
        self.users[key].add(self.now)
        return self.bound.get(key, ON_TIME)

    def event(self, src, pc, stream, regs, mem, bound):
        """paths start here, this many clocks after an event"""
        if pc < len(self.code):
            state = self.state(pc, stream, regs, mem)
            if self.raise_to((src, state), *bound):
                self.todo[src, state] = None

    def targets(self, v):
        """code addresses a register may hold"""
        if isinstance(v, tuple):                        # loaded from a word of memory
            self.users[v].add(self.now)
            return sorted(self.kept[v])
        return [] if v is None else [v]

    def handler(self, state):
        """where a failed claim leads"""
        pc, stream, vals = state
        regs, mem = self.parts(vals)
        ways = self.targets(regs[H])
        if not ways:
            self.notes.add(f"a claim near line {self.line(pc)} may fail while no handler is known, so paths behind it are missing")
        return [(self.state(to & 511, stream, {**regs, H: to}, mem), self.turn) for to in ways]

    def nexts(self, state):
        """where an instruction which meets no port may lead, and clocks until a next one"""
        pc, stream, vals = state
        s, turn = self.code[pc], self.turn
        regs, mem = self.parts(vals)

        def on(to=pc + 1, add=0):
            return self.state(to & 511, stream, regs, mem), turn + add

        def put(r, v, to=pc + 1, add=0):
            return self.state(to & 511, stream, {**regs, r: v} if r in KEPT else regs, mem), turn + add

        if s.kind == 1:
            if s.op == 10:
                return [(self.state(pc + 1, stream, {**regs, X: None, **({Y: None} if s.w >> 5 & 1 else {})}, mem), turn)]
            if s.op == 11:
                known = dict(mem).get(s.place)
                return [put(s.into, known if known is not None else s.place if s.place in self.saved else None)]
            if s.op == 12:
                if s.place in self.saved:
                    v = regs.get(s.a)
                    v = v if isinstance(v, int) else None
                    if v is not None and v not in self.kept[s.place]:
                        self.kept[s.place].add(v)
                        for user in self.users[s.place]:
                            self.todo[user] = None
                    mem = tuple((p, v if p == s.place else old) for p, old in mem)
                return [on()]
            return [put(s.into, value(s, {r: v for r, v in regs.items() if isinstance(v, int)}))]
        if s.kind == 2:
            v = 0 if s.a == ZERO else regs.get(s.a)
            if s.claim:
                return ([] if s.a == ZERO and s.cond == 1 else [on()]) + self.handler(state)
            if s.cond == 7:
                return [on(s.to)]
            if s.cond == 6:
                if not isinstance(v, int):
                    return [on(s.to), put(s.a, 0)]
                return [put(s.a, v - 1 & 0xFFFF, pc + 1 if v == 1 else s.to)]
            if isinstance(v, int):
                bit = v >> (s.n & 15) & 1
                return [on(s.to if [v == s.n, v != s.n, v < s.n, v >= s.n, bit, not bit][s.cond] else pc + 1)]
            return [put(s.a, s.n, s.to) if s.cond == 0 else on(s.to), put(s.a, s.n) if s.cond == 1 else on()]
        if s.op == 0:
            return []
        if s.op == 1:
            return [put(X, i, add=self.fork - turn) for i in range(s.v & 15)]
        if s.op == 7:
            return [on(add=self.fork - turn)]
        if s.op == 8:
            ways = self.targets(regs.get(s.a))
            if not ways:
                self.notes.add(f"a jump on line {self.line(pc)} takes its place from a register, so paths behind it are missing")
            return [on(s.v + to) for to in ways]
        if s.op == 9:
            return [put(s.into, pc + 1, s.v)]
        if s.idle:                                      # time still counts from a last event, maybe one before this stream
            return [(self.state(pc + 1, None, regs, mem), turn + self.look(("before", stream))[0])]
        return [put(s.into, None) if s.op == 5 else on()]

    def meets(self, state):
        """does this instruction take part in a burst"""
        pc, stream, _ = state
        return self.code[pc].burst or stream is not None and (self.code[pc].io or self.code[pc].sync)

    def fails(self, pc, regs):
        """may this burst end before its last round"""
        s, mode, any_mode = self.code[pc], regs[MODE], not isinstance(regs[MODE], int)
        return (s.claims or regs[GUARD] != 0 or s.edges and (any_mode or mode >> 8 & 1) or
                s.get and (any_mode or mode >> 9 & 7))

    def follow(self, src, first):
        """takes all paths from an event until each meets a port again, and keeps a longest one to each"""
        after, order, seen, stack = {}, [], {first}, [(first, None)]
        while stack:
            st, kids = stack.pop()
            if kids is None:
                after[st] = [] if st[0] >= len(self.code) or self.meets(st) else self.nexts(st)
                kids = iter(after[st])
            for k, _ in kids:
                if k not in seen:
                    seen.add(k)
                    stack += [(st, kids), (k, None)]
                    break
            else:
                order.append(st)
        order.reverse()
        clocks, why = self.bound[src, first]
        rank, most, back = {st: i for i, st in enumerate(order)}, {first: clocks}, {first: None}
        more = collections.defaultdict(set, {first: set(why)})
        for st in order:
            for k, add in after[st]:
                if rank[k] <= rank[st]:
                    more[k].add("a loop")               # one without an event, taken once here
                elif most.get(k, -1) < most[st] + add:
                    most[k], back[k] = most[st] + add, st
        for st in order:
            if st[0] >= len(self.code):
                continue
            if self.meets(st):
                path, at = [], st
                while at is not None:
                    path.append(at[0])
                    at = back[at]
                self.arrive(src, st, most[st], path[::-1], frozenset(more[st]))
                continue
            s, held = self.code[st[0]], set()
            if s.held:
                held.add(s.held)
            if s.alone and self.guesses:
                held.add("rivals")
            if s.idle:
                held |= self.look(("before", st[1]))[1]
            for k, _ in after[st]:
                more[k] |= more[st] | held
            if s.spawns:
                regs, mem = self.parts(st[2])
                self.event(src, s.v & 511, None, {**regs, X: 1}, mem, (most[st] + self.born, frozenset(more[st] | held)))

    def due(self, s, regs):
        """delays of a burst's steps, none for an edge or an unknown one"""
        due = [regs[Q if t == "q" else P] if t in TIMED else None for t in s.steps]
        return [d if isinstance(d, int) else None for d in due]

    def lasts(self, s, due):
        """clocks one round of a burst takes at least, 0 if nobody knows"""
        if s.edges:
            return self.period or 0
        return sum(due) if None not in due else 0

    def lateness(self, s, regs, ready, more):
        """a late event leaves its lateness to a next timed one, while an edge or `now` starts to count anew

        gives how late a burst's first event may be, and its last one"""
        due = self.due(s, regs)
        if s.first not in TIMED or self.period is not None:
            return ON_TIME, ON_TIME
        if None in due[:1]:
            more |= {UNKNOWN}
        late = max(0, ready - due[0]) if due[0] is not None else 0, more
        if any(t not in TIMED for t in s.steps):
            return late, ON_TIME
        if None in due:
            more |= {UNKNOWN}
        # each late event still takes a clock
        return late, (max(0, ready - s.rounds * (sum(due) - len(due)) - 1) if None not in due else 0, more)

    def note(self, table, pc, src, ready, path, delay, more):
        old = table.setdefault(pc, {}).get((src, delay), (-1, None, NONE))
        table[pc][src, delay] = *((ready, path) if ready > old[0] else old[:2]), more | old[2]

    def arrive(self, src, state, clocks, path, more):
        """a path meets a port, so note it, and new paths start from what this burst does"""
        pc, stream, vals = state
        s, (regs, mem) = self.code[pc], self.parts(vals)
        ready, over, word = self.lead + clocks + self.turn, ON_TIME, 0
        if stream is not None:
            old = self.code[stream]
            due = self.due(old, regs)
            if self.fails(stream, regs):
                add, why = self.look(("first", stream))
                rest = max(0, clocks - due[0]) if src[0] == "word" and due[0] else clocks       # no sooner than a next step
                for (to, _, _), _ in self.handler(state):
                    self.event(("failure", stream), to, None, regs, mem, (rest + self.turn + add, more | why))
            if not old.put and (s.burst or s.sync):
                return                                  # such a stream ends by a failure or not at all
            # a sending stream ends once it has no word, maybe while this thread still computed
            word = old.rounds * self.lasts(old, due)
            if word and src[0] == "start":              # its first delay counts from an event before
                wait = self.waits.get(stream, due[0] or 0)
                word = max(1, word - (due[0] or 0) + wait - self.look(("before", stream))[0])
            add, why = self.look(("last", stream))
            over = max(0, clocks - word) + add, more | why
        if not (isinstance(regs[MODE], int) and regs[MODE] >> 13 & 1):          # tape stands still for a late burst
            if stream is not None and s.io:
                self.note(self.words, pc, src, ready, path, word * (1 if s.gives else 2) or None, more)    # one more word may wait
            if s.burst:
                if stream is not None:
                    src, ready, more, path = ("end", stream), self.lead + over[0] + self.turn, over[1], [pc]
                delay = self.due(s, regs)[0] if s.first in ("p", "q") else None
                if s.edge and isinstance(regs[MODE], int) and regs[MODE] >> 8 & 1 and isinstance(regs[Q], int):
                    delay = regs[Q]                     # this edge has to come within q
                self.note(self.bursts, pc, src, ready, path, delay, more)
        if s.burst:
            late, last = self.lateness(s, regs, ready, more)
            if s.stream:
                wait = self.due(s, regs)[0]
                self.waits[pc] = min(self.waits.get(pc, ENDLESS), wait if wait is not None else ENDLESS)
                self.raise_to(("before", pc), ready, more)
                self.raise_to(("first", pc), *late)
                self.raise_to(("last", pc), *last)
                self.event(("start", pc), pc + 1, pc, regs, mem, ON_TIME)
            else:
                self.event(("end", pc), pc + 1, None, regs, mem, last)
                if self.fails(pc, regs):
                    for (to, _, _), _ in self.handler(state):
                        self.event(("failure", pc), to, None, regs, mem, late)
        elif s.sync:                                    # this one ran again once its stream had ended
            self.event(("end", stream), pc + 1, None, regs, mem, (over[0] + self.turn, over[1]))
        else:                                           # outside edges are taken to leave time for each word
            for (to, st, new), _ in self.nexts(state):
                self.event(("word", stream), to, st, *self.parts(new), (self.turn + (over[0] if word else 0), over[1]))

    def slowest(self):
        """for each burst its latest start, a source, a path from there, a delay it has to keep, and what may add clocks"""
        out = {}
        for pc, rows in self.bursts.items():
            (src, delay), (ready, path, _) = max(rows.items(), key=lambda r: r[1][0])
            out[pc] = ready, src, path, delay, NONE.union(*(r[2] for r in rows.values()))
        return out

    def needs(self):
        """clocks an outside clock needs for a period if it stays high as long as low, and a path which needs so many"""
        most = 0, None
        for pc, rows in self.bursts.items():
            edge = self.code[pc].edge
            for ((what, at), _), (ready, path, more) in rows.items():
                if edge and what != "start" and not more - {UNKNOWN}:
                    last = set(self.code[at].steps[-1:] if what in ("end", "word") else self.code[at].steps)
                    clocks = max(ready * (edge in last), 2 * ready * bool(last & (set(EDGES) - {edge})))
                    most = max(most, (clocks, path), key=lambda m: m[0])
        for pc, rows in self.words.items():
            for ((what, at), _), (ready, path, more) in rows.items():
                if self.code[at].edges and not more - {UNKNOWN}:                # each word lasts for some periods
                    ready += self.bound.get(("before", at), ON_TIME)[0] * (what == "start")
                    lasts = self.code[at].rounds * (1 if self.code[pc].gives else 2)
                    most = max(most, (-(-ready // lasts), path), key=lambda m: m[0])
        return most

    def margin(self):
        """how much shorter all delays could be with each burst and each word still in time, and a path which allows no more"""
        least = None
        for table in self.bursts, self.words:
            for rows in table.values():
                for (_, delay), (ready, path, more) in rows.items():
                    if delay is not None and not more - {UNKNOWN} and (least is None or delay / ready < least[0]):
                        least = delay / ready, path
        return least

    def open(self):
        """bursts with a deadline behind something nobody can count here"""
        return sum(any(more - {UNKNOWN} and (delay is not None or self.code[pc].edge and what != "start")
                       for ((what, _), delay), (_, _, more) in rows.items()) for pc, rows in self.bursts.items())

    def least(self):
        """clocks a delay which only a run can tell has to be at least, and how many bursts have one"""
        waits = [ready for pc, rows in self.bursts.items() if self.code[pc].first in ("p", "q")
                 for (_, delay), (ready, _, more) in rows.items() if delay is None and not more - {UNKNOWN}]
        return max(waits, default=0), len({pc for pc, rows in self.bursts.items() if self.code[pc].first in ("p", "q")
                                           and any(delay is None for _, delay in rows)})


def fastest(prog, turn, starts=(0,)):
    """bounds beside a fastest outside clock which leaves time for each burst"""
    low = Pace(prog, turn, starts, ENDLESS).needs()[0]
    best = Pace(prog, turn, starts, low)
    high = best.needs()[0]
    if high > low:                                      # a slower clock leaves more time for each word
        best = Pace(prog, turn, starts, high)
    while high - low > 1:
        half = (low + high) // 2
        p = Pace(prog, turn, starts, half)
        if p.needs()[0] > half:
            low = half
        else:
            high, best = half, p
    return best


def summary(prog, turn, starts=(0,)):
    """how much shorter all delays could be, a fastest outside clock in MHz, and paths which decide"""
    p = fastest(prog, turn, starts)
    clocks, path = p.needs()
    margin, why = p.margin() or (None, None)
    return p, margin, why, MHZ / max(clocks, p.period) if path else None, path


def table(progs, threads):
    """a line of numbers for each program on a chip where so many threads run"""
    n = threads - 1
    print(f"program,delays alone,delays beside any {n} threads,delays beside {n} which fork,outside clock alone,outside clock beside "
          f"any {n} threads,outside clock beside {n} which fork,delays from memory,clocks each needs beside any {n} threads,open")
    for name, prog in progs:
        rows = [summary(prog, turn) for turn in (ALONE, threads + 2, 2 * threads + 2)]
        least, several = rows[1][0].least()
        cells = [f"{r[1]:.2f}" if r[1] else "" for r in rows] + [f"{r[3]:.3f}" if r[3] else "" for r in rows]
        print(",".join([name, *cells, str(several), str(least or ""), str(rows[1][0].open())]), flush=True)


def read(path):
    """name and words of a program, or of each program in a plan, and how many threads may run beside each other"""
    try:
        with open(path) as f:
            text = f.read()
        if path.endswith(".txt"):
            parts = join.plan(text)
            used = join.join(parts)[1]
            return [(part[0], asm.assemble(join.source([part]), part[0])) for part in parts], sum(u["threads"] for u in used)
        return [(os.path.basename(path)[:-2], asm.assemble(text, path))], asm.SLOTS
    except (OSError, asm.AsmError) as e:
        sys.exit(f"counting stopped, {e}")


def main():
    paths = [a for a in sys.argv[1:] if a.endswith((".s", ".txt"))]
    lines = [a for a in sys.argv[1:] if a not in paths]
    files = [read(path) for path in paths]
    progs = [one for some, _ in files for one in some]
    if len(progs) > 1 and not lines:
        return table(progs, max(threads for _, threads in files))
    if len(progs) != 1 or len(lines) > 1 or not all(a.isdigit() for a in lines):
        sys.exit("usage pace.py program.s [line]")
    prog = progs[0][1]

    def text(path):
        return "\n".join(f"{prog.lines[at][0]:6d}  {prog.lines[at][1].split('#')[0].rstrip()}" for at in path)
    if lines:
        full = Pace(prog)
        slow = {full.line(pc): row for pc, row in full.slowest().items()}
        if int(lines[0]) not in slow:
            sys.exit(f"no burst begins on line {lines[0]}, so name a line with do")
        ready, (what, at), path, *_ = slow[int(lines[0])]
        print(f"ready {ready} clocks after {what} on line {full.line(at)}, beside any 13 threads\n{text(path)}")
        return
    for name, turn in ("alone", ALONE), ("beside any 13 threads", ANY), ("beside 13 threads which fork", FORKS):
        p, margin, why, clock, path = summary(prog, turn)
        least, several = p.least()
        print(name)
        if margin:
            print(f"  each delay is at least {margin:.2f} times what it has to be")
        if several:
            print(f"  {several} bursts take a delay from memory, which has to be at least {least} clocks")
        if clock:
            print(f"  an outside clock may run at {clock:.3f} MHz")
        if p.open():
            print(f"  {p.open()} bursts have no bound, as a loop, a queue or a rival may hold them up")
    if why and margin < 1:
        print(f"a shortest delay is missed on this path\n{text(why)}")
    if path:
        print(f"this path decides how fast an outside clock may be\n{text(path)}")
    for note in sorted(p.notes):
        print(note)


if __name__ == "__main__":
    main()
