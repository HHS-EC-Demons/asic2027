#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""strangers and exams for our player on an fpga board, and a judge of what our recorder heard there

usage tracks.py serve                       a line of json for each question of board/ears.py and board/tight.py
      tracks.py paper seed count [part/parts]     how many languages our learner gets from such talks, without any chip
      tracks.py paper again               languages of learn/again.txt, which our learner has to get
this process alone knows a true language, and our learner is another one which gets words of our tape and nothing else
"""

import hashlib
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
from ours import limits, tries                                      # noqa: E402
from sheet import Mistake, Sheet                                    # noqa: E402

if "paper" in sys.argv:                 # only our bench has this file
    sys.path.append(os.path.join(HERE, "..", "board"))
    import ears                                                     # noqa: E402

LOOK = 23               # bytes of a cycle until our host has looked for a newest word
REEL = 3800             # changes of one part, since our player holds 4,096 entries and a long silence takes some
OVER = 40               # changes a part has once more from a part before it, so our host can join both
FRESH = 470             # new words our tape holds each time it stops, so it also has some our host knows already
TICK = 50000            # clocks between two looks away in board/window.s
QUIET, REST = 100000, 5000      # clocks of silence before and behind a part
ENTRY = 1 << 20         # clocks one entry of our player lasts at most
EARLY = 8               # clock at which a wire of our player tells where a track begins
STRAY, LET, LATE = 0.1, 0.25, 1.01      # of a unit, of a bit, and clocks a level change may be off, first two as in invented/bench.cpp
QUEUE = 16              # words a queue of our chip holds
WORD = 1250             # clocks a word takes from our host to our chip
LONG = 1.2e6            # clocks of an exchange, from here on one run plays only two
SEEN = 3000             # words of our recorder in one run, which holds 4,096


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
def strangers(text, name):
    """same two sides as in our simulation, which say same words at same times"""
    side = talk.Side(text, name)
    side.all()
    return side


def shortest(first, changes):
    """fewest clocks a wire keeps a level, as our host works it out from its first words"""
    since, least, was = {}, 1 << 30, first
    for t, v in changes:
        for i in range(4):
            if (v ^ was) >> i & 1:
                least = min(least, t - since[i]) if i in since else least
                since[i] = t
        was = v
    return least


def marked(first, changes, host):
    """will our host mark time in this talk, a little sooner than it does"""
    return shortest(first, changes[:host["look"]]) >= 0.98 * host["slow"]


def follows(moves, slow, host):
    """does our host get all words of a part while it plays, if it reads in cycles as board/ears.py does, also one cycle late

    host has clocks of a byte, bytes a cycle has at least, cycles which wait in our bridge, words of a read and words our tape holds"""
    times, clock, at, was, pairs = [t for t, _ in moves], 0, 1, (1, 1), 1
    looks = [1] * host["ahead"]
    while True:
        pairs += 2 * slow                                               # a look away marks time in each cycle
        head = pairs + bisect_right(times, clock + LOOK * host["byte"])
        if head - was[0] > host["full"]:                                # a look tells whether words of a read before were still there
            return False
        if clock > times[-1]:
            return True
        n = min(host["chunk"], looks[0] - at, 512 - (at & 511))         # a read ends where our tape goes on from its begin
        size = 28 + 3 * n if n else 25
        size += 12 * max(0, -((size - host["cycle"]) // 12))
        clock, at, was, looks = clock + size * host["byte"], at + n, (was[1], at), looks[1:] + [head]


def stops(moves, slow):
    """moments at which our tape stops for a part which is too fast, so each time it has some new words and a few of those before"""
    out, last = [], 0
    for k, ((t, _), (after, _)) in enumerate(zip(moves, moves[1:])):
        words = k + 1 + 2 * slow * (after // TICK)
        if words - last >= FRESH:
            out.append((t + after) // 2)
            last = words
    return out + [moves[-1][0] + REST // 2]


def reels(side, host):
    """a whole talk in parts for our player, with all levels and times as in our simulation

    our host reads a slow part while it plays. a faster one plays again and again, and our tape stops a little later each time"""
    (first, changes), out, n = talk.moves(side), [], 0
    changes = spread(changes)
    slow = marked(first, changes, host)
    while True:
        some = changes[n:n + REEL]
        moves = [(t - some[0][0] + QUIET, v) for t, v in some]
        clocks = moves[-1][0] + REST
        out.append({"play": rolled([(0, changes[n - 1][1] if n else first), *moves], clocks), "clocks": clocks, "first": n, "changes": len(moves),
                    "stops": [] if follows(moves, slow, host) else stops(moves, slow)})
        n += REEL - OVER
        if n + OVER >= len(changes):
            return out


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
        """our chip hears its own frames on a shared wire, as clocks and levels which our recorder had

        on a slow line both come on a same clock, so our recorder needs one word and not two"""
        for t, level in moves:
            self.drive(at + t - (self.unit < 1000), wire, level)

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

    a wire nobody drives reads 1 there. so one which rests low falls as our chip takes it and rises as our chip lets go, and if our chip
    takes it with a high level, a first edge we see is where this level ends"""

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
        ways = [some]
        if not s.rest and some and not some[0][1]:      # our chip takes this wire at rest, or with a first high level which nobody sees there
            ways = [some[1:], [(some[0][0] - (want[1][0] - want[0][0]) * self.unit, 1), *some]]
        whys = [self.differs(way, want, what) for way in ways]
        if all(whys):
            raise whys[0]
        way = ways[whys.index(None)]
        mine, some[:] = way[:len(want)], way[len(want):]
        self.mine += mine
        start, end = mine[0][0] - want[0][0] * self.unit, mine[-1][0] + (at - want[-1][0]) * self.unit
        if not s.rest:                      # a wire our chip lets go of rises
            if some and some[0][0] <= end + 0.75 * self.bit + LATE:
                some.pop(0)
            elif shared:
                raise Wrong(f"our chip still drives a shared wire behind {what}")
        return start, end

    def differs(self, way, want, what):
        """what is wrong with changes of a wire, if anything is"""
        for i, ((t, v), (units, level)) in enumerate(zip(way, want)):
            if v != level:
                return Wrong(f"{what} begins at a wrong level")
            if i:
                due = (units - want[i - 1][0]) * self.unit
                off = t - way[i - 1][0] - due
                if abs(off) > STRAY * self.unit + self.s.error * due + LATE:
                    return Wrong(f"level change {i + 1} of {what} comes {off:.1f} clocks off")
        if len(way) < len(want):
            return Short(f"{what} has {len(way)} of {len(want)} level changes")
        return None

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


class Exam:
    """our chip takes one side with a program from learned lines, and our player is another side as a true description has it

    our player can not wait for anybody, so a run without an answer tells first when our chip has sent a request, and a next one
    has an answer there"""

    def __init__(self, text, learned, scale, name, role):
        pair = self.pair = Pair(Sheet(text), Sheet(learned), scale)
        t = self.t = pair.true
        self.role, self.name, self.bit = role, name, CLK / t.rate
        self.turns, memory, self.image = plan(pair, role, name)
        self.data = t.wires.index("data")
        self.back = t.wires.index("back") if "back" in t.wires else self.data
        self.shared = bool(t.reply) and self.back == self.data
        rnd, self.rows = random.Random(f"{name}/{role}/wrong"), []      # same wrong bits as an exam on paper has
        for turn in self.turns:
            v = turn.values
            ask, a = encode(t, t.send, v), answer(t, v, memory) if t.reply else {}
            say = encode(t, t.reply, a) if t.reply else ""
            if turn.kind == BROKEN and role == "device":
                ask = hurt(t, t.send, v, rnd)
            elif turn.kind == BROKEN:
                say = hurt(t, t.reply, a, rnd)
            self.rows.append((turn.kind, ask, say))
        self.free = role == "controller" and not any(turn.gives for turn in self.turns)     # no word of its host starts an exchange
        every = set(range(len(t.wires)))
        if role == "device":
            self.plays = every - {self.back} | {self.data} if t.reply else every
        else:
            self.plays = {self.back} if t.reply else set()

    def wires(self):
        """where inputs uio0 to uio3 of our chip listen, to our player or to our chip's own output, and a wire which marks a beginning"""
        return [f"play{i}" if i in self.plays else 28 + i if i < len(self.t.wires) else "high" for i in range(4)], \
            f"play{Track(self.t, self.plays).mark}"

    def rnd(self, i):
        return random.Random(f"{self.name}/{self.role}/{i}/track")

    def lasts(self, row):
        """clocks of a frame"""
        return len(row) * self.bit if self.t.code == "clock" else sum(n for _, n in shapes(self.t, row)) * unit(self.t)

    def turn(self, i):
        """clocks one exchange takes at most, with a pause before it"""
        t, (_, ask, say) = self.t, self.rows[i]
        bits = 2.5 * t.gap + (sum(t.select[1:]) if t.select else 0) + (t.after[1] if say else 0) + 6
        return bits * self.bit + 1.03 * (self.lasts(ask) + self.lasts(say)) + 8000

    def records(self, i):
        """words our recorder needs for one exchange at most, one for each level change and one each 65,536 clocks"""
        (_, ask, say), quiet = self.rows[i], self.turn(i) // 65536
        if self.t.code == "clock":
            return quiet + 3 * (len(ask) + len(say) + self.t.after[0] if say else len(ask)) + 4
        return quiet + sum(len(shapes(self.t, row)) for row in (ask, say) if row) + 6

    def sessions(self):
        """exchanges of one run, as many as both queues of our chip and our recorder hold"""
        most, out, words, seen = 2 if max(map(self.turn, range(len(self.turns)))) > LONG else 4, [], [0, 0], 0
        for i, turn in enumerate(self.turns):
            now = len(turn.gives), len(turn.expects)
            words, seen = [a + b for a, b in zip(words, now)], seen + self.records(i)
            if not out or max(words) > QUEUE or seen > SEEN or len(out[-1]) == most:
                out.append([])
                words, seen = list(now), self.records(i)
            out[-1].append(i)
        return out

    def words(self, some, got):
        """raises Wrong if a host got other words than it should, or Short if only some are missing"""
        due = [w for i in some for w in self.turns[i].expects]
        if got[:len(due)] != due or not self.free and len(got) != len(due):
            raise (Short if got == due[:len(got)] else Wrong)(f"a host got {got} in place of {due}")

    def asks(self, track, clocks, some, **more):
        """one run for our bench"""
        return {"play": track.roll(clocks), "clocks": int(clocks), "gives": [], "free": False, "dry": False,
                "count": sum(len(self.turns[i].expects) for i in some), **more}

    def run(self):
        """asks for one run after another, and ends or raises Wrong"""
        yield from self.device() if self.role == "device" else self.controller()

    # ---- our chip is a device ----
    def device(self):
        for some in self.sessions():
            placed = {}                 # clocks from a request to its answer, and what our chip then hears of itself
            for _ in range(4):
                track, marks, end = self.requests(some, placed)
                got = yield self.asks(track, end + 20000, some)
                now = self.answered(Own(self.t, got["seen"]), some, marks)
                self.words(some, got["words"])
                if all(i in placed and abs(now[i][0] - placed[i][0]) <= LATE for i in now):
                    break
                placed = now            # a next request can come as early as this language lets it come
            else:
                raise Broken("our chip answers at another time in each run")

    def requests(self, some, placed):
        """all requests of one run, with what our judge needs to know of each, and when all is over"""
        t, bit, scale, track, marks = self.t, self.bit, self.pair.scale, Track(self.t, self.plays), []
        b = bit * scale
        at = 4000 + 2.2 * t.gap * max(bit, b)
        for i in some:
            (kind, ask, say), rnd = self.rows[i], self.rnd(i)
            if t.select:
                track.drive(at, t.wires.index("select"), t.select[0])
                at += t.select[1] * b
            if t.code == "clock":
                marks.append(track.clocked(at, ask, len(say), scale, rnd))
                at = marks[-1][-1]
            else:
                at = track.frame(at, self.data, ask, scale, rnd)
                marks.append(at)
                if say and kind == GOOD:
                    at += placed[i][2] if i in placed else (t.after[1] + 0.5) * bit + 1.03 * self.lasts(say)
            if self.shared and i in placed:
                track.echo(placed[i][1], self.data, self.zero(marks[-1]))
            if t.select:
                at += t.select[2] * b
                track.drive(at, t.wires.index("select"), not t.select[0])
            at += t.gap * b + 2
            if kind != GOOD:
                at += (64 + 2 * t.gap + (t.after[1] if say else 0)) * bit + 1.5 * (self.lasts(ask) + self.lasts(say))
        return track, marks, at

    def zero(self, mark):
        """clock from which on we count what our chip says"""
        return mark[0] if self.t.code == "clock" else mark

    def answered(self, own, some, marks):
        """pauses before all answers of our chip in clocks, each with all changes of a wire our chip shares and when it ends"""
        t, bit, role, out = self.t, self.bit, self.t.wires[self.back], {}
        for i, mark in zip(some, marks):
            (kind, ask, say), first, pause, end = self.rows[i], len(own.mine), 0, 0
            if t.code == "clock" and say:
                takes = mark[t.kind != "first"::2][len(ask) + t.after[0]:]
                own.taken(role, takes, say if kind == GOOD else "1" * len(say), "an answer")
                if not own.until(role, mark[-1] + bit) and self.shared:
                    raise Wrong("our chip still drives a shared wire behind an answer")
            elif say and kind == GOOD:
                start, end = own.frame(role, say, "an answer", self.shared)
                pause, end = start - mark, end - mark
                if not (t.after[0] - LET) * bit - LATE <= pause <= (t.after[1] + LET) * bit + LATE:
                    raise Wrong(f"an answer comes after {pause / bit:.2f} bits")
            if say and (t.code != "clock" and kind == GOOD or t.code == "clock" and self.shared):
                out[i] = pause, [(a - self.zero(mark), v) for a, v in own.mine[first:]], end
        for wire, left in own.moves.items():
            if left and not (t.code == "clock" and wire == role and len(left) == 1 and left[0][1]):       # it lets go of a wire of its own
                raise Wrong(f"our chip moves {wire} where nobody asked")
        return out

    # ---- our chip is a controller ----
    def controller(self):
        for some in self.sessions():
            placed, echo, gives, more = [], [], [w for i in some for w in self.turns[i].gives], 1
            for _ in range(2 * len(some) + 4):
                track, ends = self.replies(some, placed)
                track.echo(echo, self.data)
                left = [k for k, i in enumerate(some) if k >= len(placed) and self.answers(i)]
                clocks = more * sum(self.turn(i) for i in (some[:left[0] + 1] if left and self.t.code != "clock" else some)) + 20000
                got = yield self.asks(track, clocks + WORD * len(gives), some, gives=gives, free=self.free, dry=bool(left))
                own = Own(self.t, got["seen"])
                try:
                    now = self.served(own, some, placed, ends)
                except Short:
                    if more > 1:
                        raise
                    more = 2.5
                    continue
                echo = own.mine if self.shared else []
                if now is None:
                    self.words(some, got["words"])
                    break
                placed = now
            else:
                raise Broken("our chip sends at another time in each run")

    def answers(self, i):
        """true if our player has to answer this request"""
        kind, _, say = self.rows[i]
        return bool(say) and kind != SILENT

    def replies(self, some, placed):
        """answers behind requests whose end we know, with when each answer ends"""
        t, other, track, ends = self.t, 2 - self.pair.scale, Track(self.t, self.plays), []
        for i, place in zip(some, placed):
            (_, ask, say), rnd = self.rows[i], self.rnd(i)
            if place is None:
                ends.append(None)
            elif t.code == "clock":
                track.shifted(place, self.back, say, len(ask) + t.after[0], rnd)
                ends.append(place[-1])
            else:                       # first a longest pause, then a shortest
                part = 1 - i if i < 2 else rnd.random()
                at = place + (t.after[0] + (t.after[1] - t.after[0]) * part) * self.bit * other
                ends.append(track.frame(at, self.back, say, other, rnd))
        return track, ends

    def served(self, own, some, placed, ends):
        """where answers belong if one is missing or came at a wrong time, or nothing once all are in place"""
        t, bit, placed, end, same = self.t, self.bit, list(placed), None, True
        rest = (t.gap * min(1, self.pair.scale) - LET) * bit - LATE     # whoever was heard may count this pause with a fast clock
        for k, i in enumerate(some):
            (kind, ask, say), on = self.rows[i], None
            if t.select:
                on = own.change("select", t.select[0], "no select comes")
                if k and on < end + rest:
                    raise Wrong(f"select rests {(on - end) / bit:.1f} bits")
            if t.code == "clock":
                place = own.clock(2 * (len(ask) + (t.after[0] + len(say) if say else 0)))
                own.taken("data", place[t.kind != "first"::2][:len(ask)], ask, "a request")
                start, stop = place[0], place[-1]
            else:
                start, stop = own.frame("data", ask, "a request", self.shared)
                place = stop
            if on is not None and start < on + (t.select[1] - LET) * bit - LATE:
                raise Wrong(f"a request starts {(start - on) / bit:.1f} bits after select")
            if on is None and k and start < end + rest:
                raise Wrong(f"wires rest {(start - end) / bit:.1f} bits between frames")
            if self.answers(i):
                far = [abs(a - b) for a, b in zip(place, placed[k])] if t.code == "clock" and k < len(placed) else \
                    [abs(place - placed[k])] if k < len(placed) else [LATE + 1]
                if max(far) > LATE:         # an answer missed its place, so what follows may come at another time
                    placed[k:] = [place]
                    if t.code != "clock":
                        return placed
                    same = False
                elif t.code != "clock":
                    stop = ends[k]
            elif k == len(placed):
                placed.append(None)
            if t.code == "clock" and self.shared:
                own.until("data", stop + bit)
            if t.select:
                off = own.change("select", not t.select[0], "select stays on")
                if kind == GOOD and off < stop + (t.select[2] - LET) * bit - LATE:
                    raise Wrong(f"select ends {(off - stop) / bit:.1f} bits after a frame")
                stop = off
            end = stop
        for wire, left in own.moves.items():
            if left and not self.free and not (t.code == "clock" and wire == "data"):
                raise Wrong(f"our chip moves {wire} behind a last exchange")
        return None if same else placed


# ---- questions of board/ears.py and board/tight.py ----
def summed(prog, poly):
    """a short sum of a program with its data words and its polynomial"""
    return hashlib.sha256(repr((prog.code, sorted(prog.data.items()), poly)).encode()).hexdigest()[:8]


def reads(text):
    """whether these lines follow all rules of docs/describe.md, which a copy with one wrong detail may not"""
    try:
        return Sheet(text)
    except Mistake:
        return None


class Server:
    exam = None

    def talk(self, seed, n, host):
        """what our player has to play for one language, for a host which reads at this pace, and roles without a program"""
        text, name = run.draw.text(run.draw.draw(seed, n)), f"{seed}/{n}"
        side = strangers(text, name)
        parts = reels(side, host)
        return {"n": n, "text": text, "name": name, "scale": side.scale, "stopped": limits(text), "exchanges": len(side.ends), "reels": parts}

    def examine(self, text, name, scale, learned, role, program=None, some=None):
        """an exam for one side, with a program of other lines as a control"""
        try:
            exam = Exam(text, learned, scale, name, role)
            _, prog, poly = describe.write(program or learned, role, some or tries())
        except Wrong as e:
            return {"why": f"without a run, {e}"}
        except Limit as e:
            return {"why": f"our compiler stops, {e}"}
        except Mistake as e:
            return {"why": f"nobody can read it, {e}"}
        hear, mark = exam.wires()
        self.exam = exam.run()
        return {"code": prog.code, "data": sorted({**dict(enumerate(exam.image)), **prog.data}.items()), "poly": poly, "hear": hear,
                "mark": mark, "idle": Track(exam.t, exam.plays).start(), "sum": summed(prog, poly), "exchanges": len(exam.turns),
                "passed": sum(len(t.gives) + len(t.expects) for t in exam.turns), **next(self.exam)}

    def tight(self, seed, n, role, salt, wrong=False):
        """an exam for a program of true lines, whose stranger has a clock as far off as this protocol allows, and if asked one wrong detail"""
        p, name = run.draw.draw(seed, n), f"{seed}/{n}/{salt}"
        text = program = run.draw.text(p)
        if wrong:
            text = next(filter(reads, (run.draw.text(run.draw.spoil(p, role, run.draw.Dice(f"{name}/{role}/{k}"))[0]) for k in range(99))))
        scale = 1 + random.Random(f"{name}/{role}/scale").choice((-1, 1)) * Sheet(text).error
        return self.examine(text, name, scale, text, role, program, describe.TRIES)

    def next(self, seen, words):
        try:
            return self.exam.send({"seen": seen, "words": words})
        except StopIteration:
            return {"why": ""}
        except Wrong as e:
            return {"why": str(e), "missing": isinstance(e, Short)}

    def controls(self, name, learned):
        """changed copies of learned lines, each has to fail"""
        return {"a changed detail": run.changed(learned, name), "swapped wires": run.swapped(learned, name)}


def serve():
    server = Server()
    for line in sys.stdin:
        q = json.loads(line)
        try:
            a = getattr(server, q.pop("do"))(**q)
        except Exception as e:
            a = {"broken": f"{type(e).__name__}, {e}"}
        print(json.dumps(a), flush=True)


# ---- tries without a chip ----
def word(level, clocks):
    return level << 12 | (clocks if clocks < 2048 else 0x800 | min(clocks // 64, 0x7FF))


def taped(first, changes, looks, back):
    """words our chip writes, where a look away hides each change until our chip is back"""
    out, last, now, away = [word(first, 7)], 0, first, False
    todo = [(t, 0, v) for t, v in changes] + [(t, 1, None) for t in looks] + [(t + back, 2, None) for t in looks]
    for t, what, level in sorted(todo, key=lambda e: e[:2]):
        now = level if what == 0 else now
        away = what == 1 or away and what == 0
        if what or not away:
            out.append(word(talk.AWAY if away else now, t - last))
            last = t
    return out


def on_paper(side, slow, beat=95000):
    """a line as our tape and our host make it, with a look away every so many clocks if it is a slow one"""
    first, changes = talk.moves(side)
    changes = [(t - changes[0][0] + QUIET, v) for t, v in spread(changes)]
    words = taped(first, changes, range(QUIET, changes[-1][0], beat) if slow else [], 3)
    try:
        return [ears.line_of(ears.joined([], ears.cleaned(words) if slow else words, 0, len(changes)))]
    except ears.Torn as e:
        raise run.Broken(str(e)) from None


def tried(what):
    """number, verdict and reason of one language, as learn/run.py gives these"""
    seed, i = what
    r = run.drawn(seed, i)
    side = strangers(r["text"], f"{seed}/{i}")
    r.update(scale=side.scale, stopped=limits(r["text"]))
    try:
        r["learned"], r["why"] = run.learner(on_paper(side, marked(*talk.moves(side), ears.HOST)))
        if r["learned"]:
            run.on_paper(r)
    except run.Broken as e:
        r["broken"] = str(e)
    return i, run.verdict(r), r["broken"] or r["why"] or r["sides"] or r["stopped"]


def paper(seed, some):
    """a verdict for each language, and how many have each"""
    count = dict.fromkeys(run.ORDER, 0)
    with multiprocessing.Pool(int(os.environ.get("JOBS", os.cpu_count()))) as pool:
        for i, what, why in pool.imap(tried, [(seed, i) for i in some]):
            count[what] += 1
            if what != "learned":
                print(i, what, why, flush=True)
    print(", ".join(f"{n} {what}" for what, n in count.items()), flush=True)


def again(name):
    """languages which our learner once missed by a fault of its own, each line has a seed and a number"""
    with open(name) as f:
        missed = [(*what, v, why) for what in (line.split() for line in f) if what for _, v, why in [tried((what[0], int(what[1])))] if v != "learned"]
    for seed, i, v, why in missed:
        print(seed, i, v, why)
    sys.exit(bool(missed))


if __name__ == "__main__":
    if sys.argv[1] == "serve":
        serve()
    elif sys.argv[2] == "again":
        again(os.path.join(os.path.dirname(os.path.abspath(__file__)), "again.txt"))
    else:
        first, step = map(int, (sys.argv[4] if len(sys.argv) > 4 else "1/1").split("/"))
        paper(sys.argv[2], range(first - 1, int(sys.argv[3]), step))
