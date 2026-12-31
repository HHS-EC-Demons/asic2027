#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""strangers and exams for our player on an fpga board, and a judge of what our recorder heard there

usage tracks.py serve                       a line of json for each question of board/ears.py
      tracks.py paper seed count [part/parts]     how many languages our learner gets from such talks, without any chip
this process alone knows a true language, and our learner is another one which gets words of our tape and nothing else
"""

import json
import multiprocessing
import os
import random
import sys
from bisect import bisect_right

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "invented"), os.path.join(HERE, "..", "tools")]
import describe                                                     # noqa: E402
import run                                                          # noqa: E402
import talk                                                         # noqa: E402
from bits import CLK, Wrong, answer, encode, shapes, unit           # noqa: E402
from exam import BROKEN, GOOD, SILENT, Pair, hurt, plan             # noqa: E402
from lines import Limit                                             # noqa: E402
from ours import limits                                             # noqa: E402
from sheet import Mistake, Sheet                                    # noqa: E402

if "paper" in sys.argv:                 # only our bench has this file
    sys.path.append(os.path.join(HERE, "..", "board"))
    import ears                                                     # noqa: E402

EXCHANGES = 40          # as many as a slow line has in our simulation
CLOSE = 10              # exchanges which come after a pause of usual length, with fewer our learner can not know a shortest one
MORE = 20               # changes our host then hears of a next exchange
REEL = 3800             # changes of one part, since our player holds 4,096 entries and a long silence takes some
QUIET = 100000          # clocks of silence around a part, and twice a gap of this language if this is more
ENTRY = 1 << 20         # clocks one entry of our player lasts at most
EARLY = 8               # clock at which a wire of our player tells where a track begins
STRAY, LET, LATE = 0.1, 0.25, 1.01      # of a unit, of a bit, and clocks a level change may be off, first two as in invented/bench.cpp
QUEUE = 16              # words a queue of our chip holds
WORD = 1250             # clocks a word takes from our host to our chip
LONG = 1.2e6            # clocks of an exchange, from here on one run plays only two
SEEN = 3000             # level changes of one run, since our recorder holds 4,096


class Broken(Exception):
    """a fault of our own scripts or of a board"""


class Short(Wrong):
    """our recorder ended too early, or our chip never came that far"""


# ---- what our player gets ----
def rolled(spans, clocks):
    """entries of 3 bytes, clocks above four levels, from pairs of a clock and levels, until so many clocks are over"""
    out, times = [], [at for at, _ in spans[1:]] + [clocks]
    for (at, level), end in zip(spans, times):
        n = max(2, end - at)
        while n:
            part = n if n < ENTRY else min(n - 2, ENTRY - 1)        # an entry lasts 2 clocks at least
            out.append((part << 4 | level).to_bytes(3, "big"))
            n -= part
    return b"".join(out).hex()


def spread(spans):
    """same levels with 2 clocks between any two changes"""
    out = []
    for at, level in spans:
        out.append((max(at, out[-1][0] + 2) if out else at, level))
    return out


# ---- two strangers talk ----
def strangers(text, name, exchanges=EXCHANGES):
    """same two sides as in our simulation, which say same words at same times, until so many exchanges are over"""
    least, talk.LEAST = talk.LEAST, 0
    try:
        side = talk.Side(text, name)
        side.all(exchanges)
    finally:
        talk.LEAST = least
    return side


class Host:
    """how our bench reads our tape, so strangers know how long they have to rest"""

    def __init__(self, beat, ahead, chunk, room):
        """clocks of a cycle, cycles which wait in our bridge, words our host reads in each, and changes our tape holds for sure"""
        self.beat, self.ahead, self.chunk, self.room = beat, ahead, chunk, room
        self.times, self.cycle, self.at = [], 0, 0

    def keeps(self, more):
        """takes level changes at these clocks if our host reads each before a newer one is written over it"""
        times, cycle, at = self.times + more, self.cycle, self.at
        while True:
            seen = (cycle + 2) * self.beat          # a look right behind a read shows whether its words were still there
            if bisect_right(times, seen) - at > self.room:
                return False
            if seen > more[-1]:
                break
            at += min(self.chunk, max(0, bisect_right(times, (cycle - self.ahead) * self.beat) - at))
            cycle += 1
        self.times, self.cycle, self.at = times, cycle, at
        return True


class Part:
    """one reel, as levels before it, changes with their clocks, places where a new line begins, and clocks it lasts"""

    def __init__(self, level, clocks):
        self.level, self.moves, self.cuts, self.clocks = level, [], [], clocks


def messages(side):
    """each exchange with levels before it, when it begins and ends, and its changes"""
    level, changes = talk.moves(side)
    borders = [(a[1] + b[0]) / 2 for a, b in zip(side.ends, side.ends[1:])] + [1 << 60]     # in a pause, since an edge may stray
    k = 0
    for (begin, end), border in zip(side.ends, borders):
        first = k
        while k < len(changes) and changes[k][0] < border:
            k += 1
        if k > first:
            yield level, begin, end, changes[first:k]
            level = changes[k - 1][1]


def placed(items, quiet, host):
    """parts with as many of these items as our tape can hold, and how many come after their usual pause

    each item is levels before it, a pause, its changes from there on, its length, and a change at which a new line begins"""
    out, close, keeps = [], 0, None
    for level, pause, moves, long, cut in items:
        for new in (False, True):           # an item which a part can not take opens a next one
            if new or not out or len(out[-1].moves) + len(moves) > REEL:
                out.append(Part(level, quiet))
                keeps, pause = Host(**host), 0
            part = out[-1]
            late = next((k for k in range(60) if keeps.keeps([part.clocks + pause + k * host["beat"] // 2 + t for t, _ in moves])), None)
            if late is not None or not part.moves:
                break
        if late is None:                    # too long and too fast for our tape
            out.pop()
            continue
        close += bool(part.moves) and not late
        begin = part.clocks + pause + late * host["beat"] // 2
        if cut:
            part.cuts.append(len(part.moves) + cut)
        part.moves += [(begin + t, v) for t, v in moves]
        part.clocks = begin + long
    for part in out:
        part.clocks += quiet
    return out, close


def reels(side, host):
    """a talk in parts for our player, where strangers rest only if our host would lose something

    if long exchanges leave too few pauses of usual length, our host hears each together with a first piece of a next one"""
    some, quiet = list(messages(side)), int(max(QUIET, 2 * side.s.gap * side.bit * max(1, side.scale)))
    whole, last = [], None
    for level, begin, end, moves in some:
        whole.append((level, int(begin - last) if last else 0, [(t - int(begin), v) for t, v in moves], int(end - begin), 0))
        last = end
    out, close = placed(whole, quiet, host)
    if close >= CLOSE:
        return out
    cut = []
    for (level, begin, _, moves), (rest, *_, more) in zip(some, some[1:]):
        n = next(i for i in range(min(MORE, len(more)), 0, -1) if more[i - 1][1] != rest)
        both = [(t - int(begin), v) for t, v in moves + more[:n]]       # then our wires go to rest and a next line begins
        cut.append((level, QUIET, both + [(both[-1][0] + 300, rest)], both[-1][0] + 300, len(both)))
    more, _ = placed(cut, quiet, host)
    return more if sum(len(part.cuts) for part in more) > close else out


# ---- an exam ----
class Track:
    """levels our player puts on four wires, with frames of a true description whose edges stray a little"""

    def __init__(self, sheet, plays):
        """plays are wires which our player moves, and another one tells where this track begins"""
        s = self.s = sheet
        self.edges, self.rest, self.bit, self.unit = [], int(s.rest), CLK / s.rate, unit(s)
        self.idle = [1 if s.code == "clock" and w != "clock" else self.rest for w in s.wires] + [1] * (4 - len(s.wires))
        if s.select:
            self.idle[s.wires.index("select")] = int(not s.select[0])
        self.mark = next(i for i in (3, 2, 1, 0) if i not in plays)
        self.idle[self.mark] = 0
        self.drive(EARLY - 1, self.mark, 1)

    def drive(self, at, wire, level):
        self.edges.append((at, wire, int(level)))

    def echo(self, moves, wire, at=0):
        """our chip hears its own frames on a shared wire, as clocks and levels which our recorder had"""
        for t, level in moves:
            self.drive(at + t - 1, wire, level)

    def frame(self, at, wire, row, scale, rnd):
        """one frame, gives when it ends"""
        now, step = self.rest, self.unit * scale
        for level, units in shapes(self.s, row) + [(self.rest, 0)]:
            if level != now:
                now = level
                self.drive(at + 0.1 * step * rnd.uniform(-1, 1), wire, now)
            at += units * step
        return at

    def clocked(self, at, row, more, scale, rnd):
        """a request bit by bit, and clocks for so many bits of an answer, gives all edges of its clock"""
        s, n = self.s, len(row)
        data, clock, early = s.wires.index("data"), s.wires.index("clock"), s.kind == "first"
        whole = n + (s.after[0] + more if more else 0)
        t = self.bit * scale
        h = t / 2
        if not s.select:
            at += t
        edge = [at + i * h + 0.1 * h * rnd.uniform(-1, 1) for i in range(2 * whole)]
        for i in range(whole):
            shift = edge[2 * i] if not early else edge[2 * i - 1] if i else at - h / 2
            if i < n:
                self.drive(shift + 0.1 * t * rnd.random(), data, row[i] == "1")
            elif i == n and "back" not in s.wires:
                self.drive(shift + 0.1 * t * rnd.random(), data, 1)
            self.drive(edge[2 * i], clock, 1 - self.rest)
            self.drive(edge[2 * i + 1], clock, self.rest)
        return edge

    def shifted(self, edges, wire, row, ahead, rnd):
        """an answer bit by bit behind edges of our chip's clock, whose first `ahead` bits are a request and a pause"""
        early, t = self.s.kind == "first", self.bit
        for i, b in enumerate(row):
            self.drive(edges[2 * (ahead + i) - early] + (0.02 + 0.08 * rnd.random()) * t, wire, b == "1")
        self.drive(edges[2 * (ahead + len(row)) - 1 - early] + 0.25 * t, wire, 1)

    def roll(self, clocks):
        level, spans = list(self.idle), [(0, self.start())]
        for at, wire, v in sorted(self.edges, key=lambda e: e[0]):
            level[wire] = v
            word = sum(v << i for i, v in enumerate(level))
            if word != spans[-1][1]:
                spans.append((int(at) + 1, word))
        spans = spread(spans)
        return rolled(spans, max(int(clocks), spans[-1][0] + 2))

    def start(self):
        return sum(v << i for i, v in enumerate(self.idle))


class Own:
    """changes our chip makes on its wires, by clocks of our player

    a wire nobody drives reads 1 there, so one which rests low falls as our chip takes it and rises as our chip lets go"""

    def __init__(self, sheet, seen):
        s = self.s = sheet
        self.bit, self.unit = CLK / s.rate, unit(s)
        mark = next((t for (t, v), (_, was) in zip(seen[1:], seen) if v & ~was & 256), None)
        if mark is None:
            raise Broken("our recorder heard no beginning of a track")
        self.moves, self.level, self.last, self.mine = {}, {}, {}, []       # mine are changes of a shared wire, which our chip hears again
        low = {"select": bool(s.select and s.select[0]), "clock": s.code == "clock" and not s.rest}
        for i, role in enumerate(s.wires):
            some = [(t - mark + EARLY - 1, v >> 4 + i & 1) for t, v in seen]        # a wire of ours gets there a clock late
            self.level[role], self.last[role] = some[0][1], some[0][0]
            self.moves[role] = [now for now, was in zip(some[1:], some) if now[1] != was[1]]
            if low.get(role) and self.moves[role] and not self.moves[role][0][1]:
                self.last[role], self.level[role] = self.moves[role].pop(0)

    def change(self, role, level, why):
        some = self.moves[role]
        if not some:
            raise Short(why)
        if some[0][1] != int(level):
            raise Wrong(why)
        return some.pop(0)[0]

    def frame(self, role, row, what, shared):
        """takes one frame, gives when it starts and ends"""
        s, some, want, at, level = self.s, self.moves[role], [], 0, int(self.s.rest)
        for v, units in shapes(s, row) + [(level, 0)]:
            if v != level:
                want.append((at, v))
            at, level = at + units, v
        if not s.rest and some and not some[0][1]:
            some.pop(0)
        mine = some[:len(want)]
        del some[:len(want)]
        for i, ((t, v), (units, level)) in enumerate(zip(mine, want)):
            if v != level:
                raise Wrong(f"{what} begins at a wrong level")
            if i:
                due = (units - want[i - 1][0]) * self.unit
                off = t - mine[i - 1][0] - due
                if abs(off) > STRAY * self.unit + s.error * due + LATE:
                    raise Wrong(f"level change {i + 1} of {what} comes {off:.1f} clocks off")
        if len(mine) < len(want):
            raise Short(f"{what} has {len(mine)} of {len(want)} level changes")
        self.mine += mine
        start, end = mine[0][0] - want[0][0] * self.unit, mine[-1][0] + (at - want[-1][0]) * self.unit
        if shared and not s.rest:
            if not some or some[0][0] > end + 0.75 * self.bit + LATE:
                raise Wrong(f"our chip still drives a shared wire behind {what}")
            some.pop(0)
        return start, end

    def clock(self, due):
        """so many edges of our chip's clock"""
        s, mine, h = self.s, self.moves["clock"][:due], self.bit / 2
        del self.moves["clock"][:due]
        for i, (t, v) in enumerate(mine):
            if v != int(s.rest) ^ (i % 2 == 0):
                raise Wrong("a clock begins at a wrong level")
            if i and abs(t - mine[i - 1][0] - h) > (STRAY + s.error) * h + LATE:
                raise Wrong(f"half a clock lasts {t - mine[i - 1][0]} clocks and should last {h:.1f}")
        if len(mine) < due:
            raise Short(f"a clock has {len(mine)} of {due} edges")
        return [t for t, _ in mine]

    def until(self, role, at):
        """level of a wire at this clock"""
        some = self.moves[role]
        while some and some[0][0] <= at:
            self.mine.append(some[0])
            self.last[role], self.level[role] = some.pop(0)
        return self.level[role]

    def taken(self, role, takes, row, what):
        """bits of a wire at edges which take these"""
        some = self.moves[role]
        for i, (t, b) in enumerate(zip(takes, row)):
            if str(self.until(role, t)) != b:
                raise Wrong(f"bit {i + 1} of {what} is wrong")
            near = min(t - self.last[role], some[0][0] - t if some else self.bit)
            if near < STRAY * self.bit - LATE:
                raise Wrong(f"bit {i + 1} of {what} changes {near:.1f} clocks from an edge which takes it")
