# SPDX-License-Identifier: Apache-2.0
"""cases of our larger blind test for a board, each made from its seed alone, and what a board said about each

lottery.csv has a row for each case, with a short sum of all that goes to a board, answers of our simulation, and a sum of these
behind it are rows of this case only for delays of both real pins which change its answer
"""

import collections
import csv
import hashlib
import os
import pickle
import random
import signal
import struct
import traceback

import cases
import line
import readers

MOST = 4096                     # entries our player holds
FIRST = 12921                   # clocks of silence, in which our chip starts 194 clocks before a case, as in our blind test
PULL, SLOT = 15119, 3 * 601     # clocks until a first word is out, and from each to a next one
MORE = 6000                     # a case goes on for so many clocks after its name in simulation
TAIL = 78000                    # and words count for so many clocks after its last level
AFRESH = [140, 141, 142]        # data words which nine.s changes
INSIDE = 28, 29, 30, 31         # pins which end inside an fpga with few real ones
# new levels of both real pins, so each pin falls and rises alone, with its neighbour and against it
STEPS = [(0, 1), (0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1), (1, 0), (0, 1), (1, 1)]
# clocks of a rise and of a fall through our first real pin, then through our second one, where a wire inside needs one clock
# our first acorn had 01/01 and our second one 00/01
PINS = [f"{a}/{b}" for a in ("01", "00", "11") for b in ("01", "00", "11")]

KEY, ANSWER = ["kind", "seed", "start", "free"], ["input", "verdict", "ms", "answer", "words", "told"]
SAME = ["answer", "words", "told"]      # what counts as an equal answer, a time of a name is one of a few slots

Case = collections.namedtuple("Case", "row right order entries clocks sum")


def rows(text):
    """a row for each case, whose others hold answers which differ with other delays of both real pins"""
    out = []
    for row in csv.DictReader(text.splitlines()):
        pins = row.pop("pins", PINS[0])
        if pins == PINS[0]:
            out.append(row | {"others": {}})
        else:
            out[-1]["others"][pins] = row
    return out


def turned(data):
    """lottery.csv with a line for each column, which needs fewer bytes in our one file build, and back again"""
    return b"\n".join(map(b",".join, zip(*(row.split(b",") for row in data.splitlines())))) + b"\n"


def turns(rows, rnd):
    """waves in a random order with kinds in turns, each turn has as many cases of each kind"""
    waves = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in rows:
        waves[row["kind"]][row["seed"]].append(row)
    lists = [rnd.sample(list(w.values()), len(w)) for w in waves.values()]
    n = min(map(len, lists))
    return [[w for some in lists for w in some[len(some) * i // n:len(some) * (i + 1) // n]] for i in range(n)]


def short(rows, n):
    """n devices of each protocol in turns, those which need fewest bytes of some which got a name soonest"""
    out = []
    for kind in dict.fromkeys(row["kind"] for row in rows):
        soon = sorted((row for row in rows if row["kind"] == kind and row["ms"]), key=lambda row: float(row["ms"]))
        out.append(sorted(([row] for row in soon[:8 * n]), key=lambda some: len(made(some)[0].entries))[:n])
    return list(map(list, zip(*out)))


def in_order(answer):
    """wires of a case in order of pins, first two real ones and then two inside, as in check played"""
    clock, data, third = [answer.wires.get(role) for role in readers.Nine.roles[answer.kind]]
    first = [] if answer.kind == "ethernet" else [clock, third if answer.kind in ("spi", "i2c") else None, data]
    return list(dict.fromkeys(w for w in (*first, *(w for w in range(4) if w != data), data) if w is not None))


def packed(at, stop):
    """entries for our player, first levels rest while our chip starts, cut at a clock or where our player is full, and clocks of all"""
    times, levels = [0], [at[0][1] & 15]
    for clock, level in at:
        if clock >= stop or len(times) > MOST:
            break
        if level & 15 != levels[-1]:
            times.append(max(FIRST + clock, times[-1] + 2))     # an entry holds for 2 clocks at least
            levels.append(level & 15)
    times.append(max(FIRST + stop, times[-1] + 2))
    holds = [b - a for a, b in zip(times, times[1:])][:MOST]
    return b"".join((hold << 4 | level).to_bytes(3, "big") for hold, level in zip(holds, levels)), sum(holds)


def made(some):
    """all cases of one wave, a case with a name in simulation ends soon after"""
    kind, seed = {"ethernet": "eth"}.get(some[0]["kind"], some[0]["kind"]), int(some[0]["seed"])
    stops = [round(float(row["ms"]) * 60000) + MORE if row["ms"] else None for row in some]
    r = random.Random(f"{kind}{seed}flow")
    until = 1e9 if None in stops else 6e6 + max(stops) / 0.06
    wave, where, how, _ = cases.stream(kind, r, 40, seed % 2, until)
    right, state, out = cases.truth(kind, where, how), r.getstate(), []
    order = in_order(right[0])
    for row, stop in zip(some, stops):
        r.setstate(state)
        start = cases.begin(r, row["start"] != "rest")
        at, end, _ = cases.levels(wave, where, r, start, row["free"] == "noise", start + stop / 0.06 + 99 if stop else 1e9)
        entries, clocks = packed(at, min(end, stop or end))
        out.append(Case(row, right, order, entries, clocks, summed(bytes(order) + entries)))
    return out


def rest(case):
    """levels of our four wires before a first change"""
    return case.entries[2] & 15


def summed(data):
    return hashlib.sha256(data).hexdigest()[:6]


def prepared(waves, tasks=0):
    """cases of all these waves, each wave made by one of so many tasks beside this one, or by none"""
    if not tasks:
        yield from map(made, waves)
        return
    pipes, children = [], []
    try:
        for i in range(tasks):
            out, into = os.pipe()
            child = os.fork()
            if not child:
                make(waves[i::tasks], into)
            os.close(into)
            pipes.append(open(out, "rb"))
            children.append(child)
        for i in range(len(waves)):
            got = pickle.load(pipes[i % tasks])
            if isinstance(got, str):
                raise RuntimeError(got)
            yield got
    finally:
        for child in children:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        for pipe in pipes:
            pipe.close()


def make(waves, into):
    """a task of its own, which ends once nobody reads its pipe, and tells why if a wave could not be made"""
    try:
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN)
        os.closerange(3, into)
        os.closerange(into + 1, 1024)
        os.nice(10)
        with open(into, "wb") as pipe:
            for some in waves:
                try:
                    got = made(some)
                except Exception:
                    got = traceback.format_exc()
                pickle.dump(got, pipe)
                pipe.flush()
    finally:
        os._exit(0)


# ---- what goes to our bridge for one case, and what comes back

def frame(*data):
    return b"S" + len(data).to_bytes(2, "big") + bytes(data)


def starts(prog):
    """frames after a reset of our chip, its program and all other words stay"""
    words = [b for at in AFRESH for b in prog.data[at].to_bytes(2, "big")]
    return frame(0x20, 0, AFRESH[0], *words) + frame(0xA0, 0, 2, 0x4C, 0xD1, 0, 0) + frame(0x60, 0, 0)


def words_of(case):
    """how many words our host pulls, of which most are empty"""
    return (case.clocks + TAIL - PULL) // SLOT + 2


def command(case, pins, begin, back):
    """all bytes for one case, after which our bridge needs no more of this serial line until its end

    back is how many recorded changes of a case before come first, and all bytes of this one arrive meanwhile
    """
    n = 1 + 3 * words_of(case)
    wires = b"".join(bytes([ord("W"), pin, 28 + wire, ord("I"), wire, pin]) for wire, pin in zip(case.order, pins))
    return (wires + b"P" + (len(case.entries) // 3).to_bytes(2, "big") + case.entries + b"ND" + back.to_bytes(2, "big")
            + b"AGX" + begin + b"S" + n.to_bytes(2, "big") + b"\x51" + bytes(n - 1))


def places(case, begin, back):
    """where recorded changes end, where words begin and where all ends in what comes back"""
    changes = 11 + 4 * back
    first = changes + 4 + len(begin) - 9 + 1
    return changes, first, first + 3 * words_of(case)


def split(got, case, begin, back):
    """recorded changes of a case before, then words of this one with a place for each, or none if bytes are lost"""
    changes, first, end = places(case, begin, back)
    if got[:9] + got[changes:changes + 4] != b"WIWIWIWIPDAGX" or len(got) != end:
        return None
    n = min(back, int.from_bytes(got[9:11], "big"))
    return got[11:11 + 4 * n], [(i, got[at + 1] << 8 | got[at + 2]) for i, at in enumerate(range(first, end, 3)) if got[at] & 1]


def answer(case, words):
    """what these words say, as in lottery.csv"""
    said, _ = readers.Nine.read([w for _, w in words])
    ms = f"{(PULL + words[1][0] * SLOT - FIRST) / 60000:.3f}" if said else ""
    right = said and any(readers.same(t, said) for t in case.right)
    return {"input": case.sum, "verdict": "right" if right else "wrong" if said else "no name", "ms": ms,
            "answer": readers.told([said]) if said else "", "words": str(len(words)),
            "told": summed(b"".join(w.to_bytes(2, "big") for _, w in words))}


# ---- what our chip hears

def crowded(case):
    """clocks at which both real pins move at once"""
    pair, out, clock, was = sum(1 << wire for wire in case.order[:2]), [], 0, rest(case)
    for i in range(0, len(case.entries), 3):
        entry = int.from_bytes(case.entries[i:i + 3], "big")
        if (entry ^ was) & pair == pair:
            out.append(clock)
        clock, was = clock + (entry >> 4), entry & 15
    return out


def sent(case, pins, most, other=()):
    """first changes of four levels at our chip with these delays of both real pins, as clocks and levels

    edges in other, each a clock and a place in our order, come one clock later if they need none, or sooner if they need one
    """
    late = [(int(fall), int(rise)) for rise, fall in pins.split("/")] + [(1, 1)] * 2
    moves, clock, was = collections.defaultdict(int), 0, rest(case)
    for i in range(0, min(len(case.entries), 3 * most), 3):
        entry = int.from_bytes(case.entries[i:i + 3], "big")
        for place, wire in enumerate(case.order):
            if (entry ^ was) >> wire & 1:
                moves[clock + (late[place][entry >> wire & 1] ^ ((clock, place) in other))] ^= 1 << wire
        clock, was = clock + (entry >> 4), entry & 15
    out, level = [], rest(case)
    for clock in sorted(moves):
        level ^= moves[clock]
        out.append((clock, level))
    return out


def heard(raw, case):
    """same from our recorder on its own clock, once all wires rest at first levels of a case

    after its last word our wires move to pins of a next case, which our recorder also hears
    """
    first, end = rest(case), case.clocks + TAIL
    out, clock, was = [], 0, None
    for since, now in struct.iter_unpack(">HH", raw):
        clock += since
        if clock > end:
            break
        if now & 15 != was:
            was = now & 15
            out.append((clock, was))
    return out[next((i + 1 for i, (_, level) in enumerate(out) if level == first), len(out)):]


def delays(case, changes, likely):
    """delays of both real pins which fit all changes our bridge recorded, likely ones first"""
    got = apart(changes)
    return next((pins for pins in (likely, *PINS) if apart(sent(case, pins, len(got) + 6))[:len(got)] == got), "other")


def apart(changes):
    """clocks since a first change"""
    return [(clock - changes[0][0], level) for clock, level in changes]


def edges(levels, was=15):
    """clocks and new levels of each wire, which had some levels before"""
    out = [[] for _ in range(4)]
    for clock, level in levels:
        for wire, some in enumerate(out):
            if (level ^ was) >> wire & 1:
                some.append((clock, level >> wire & 1))
        was = level
    return out


def steps(n):
    """levels which show delays of first two pins, while both others move each time"""
    return [a | b << 1 | 12 * (i % 2) for i, (a, b) in enumerate(STEPS * n)]


def taped(words):
    """changes which our chip itself kept on its tape, each word has new levels and clocks since a last change"""
    out, clock = [], 0
    for w in words:
        clock += (w & 0x7FF) * (64 if w & 0x800 else 1)
        out.append((clock, w >> 12))
    return out


# ---- many cases on one board

class Play:
    """plays case after case, while bytes of a next one are already on their way"""

    AHEAD = 2                   # cases on their way behind one we read
    ROOM = 1900                 # bytes which may lie in our bridge, whose memory for these has 2,048
    TORN = 20                   # times this serial line may lose bytes
    LAMPS = 4

    def __init__(self, run, prog, most, lamp, pins=None):
        """most recorded changes come back of each case, and its name shows in binary on four lamps from this pin on"""
        self.r, self.b, self.port, self.prog, self.wires = run, run.b, run.b.port, prog, pins
        self.begin, self.most, self.lamp = starts(prog), most, lamp
        self.last, self.odd, self.torn, self.count = None, [], 0, collections.Counter()
        self.late = self.seen = self.safe(self.ready, self.measure)

    def awake(self):
        self.b.hello([self.b.baud])

    def ready(self):
        """our program in our chip, our player on four wires, and nothing on its way"""
        self.r.fresh()
        self.r.held.clear()
        self.r.load(self.prog)
        self.pins, self.name, self.waits, self.flying = self.wires or self.r.four(), 0, 0, collections.deque()
        for pin in (*self.pins, *(self.lamp + i for i in range(self.LAMPS))):
            self.b.shown[pin] = "a case"

    def safe(self, *steps):
        """what a last step gives, and if this serial line loses a byte all starts again, at most twice"""
        for left in (2, 1, 0):
            try:
                return [step() for step in steps][-1]
            except line.Lost as e:
                self.r.log("once again,", e)
                if not left:
                    raise
                steps = self.awake, self.ready, steps[-1]

    def measure(self):
        """delays of first two pins as our chip itself hears these, from its own tape, for edges alone and beside one of a neighbour

        flip flops of our bridge lie elsewhere in this fpga, so its recording may be a clock apart from this one
        """
        levels = steps(self.r.few(16, 2))       # a tape has 512 words, and each step needs three at most
        holds = [(FIRST, 15)] + [(40, level) for level in levels]
        self.alone(Case(None, None, [0, 1, 2, 3], b"".join((hold << 4 | level).to_bytes(3, "big") for hold, level in holds), FIRST + 40 * len(levels), ""))
        self.b.stop()
        sides = edges(taped(w or 0 for w in self.b.read(0x200, self.b.status()["tape"] & 511)))
        moves = [[(i, now >> pin & 1, (now ^ was) >> (pin ^ 1) & 1) for i, (was, now) in enumerate(zip([15, *levels], levels)) if (now ^ was) >> pin & 1]
                 for pin in range(4)]
        if [[level for _, level in some] for some in sides] != [[level for _, level, _ in some] for some in moves] or sides[2] != sides[3]:
            raise line.Lost(f"our chip heard {[len(some) for some in sides]} of {[len(some) for some in moves]} changes, press reset and start again")
        count = collections.Counter()
        for pin in (0, 1):
            for (clock, level), (i, _, both) in zip(sides[pin], moves[pin]):
                near = ("with" if levels[i] >> (pin ^ 1) & 1 == level else "against") if both else "alone"
                count[pin, level, near, clock - sides[2][i][0] + 1] += 1
        late = "/".join("".join(str(max((-1, 0, 1, 2), key=lambda d: count[pin, level, "alone", d])) for level in (1, 0)) for pin in (0, 1))
        self.r.log("real pins" if not self.wires else "pins inside", late, "clocks for a lone rise and a lone fall as our chip hears both,",
                   *(f"pin {pin} {'rise' if level else 'fall'} {near} {clocks} {times} times,"
                     for (pin, level, near, clocks), times in sorted(count.items())))
        return late

    def send(self, case):
        """bytes behind a recording of a case before arrive while this one comes back, so none is late once our player begins"""
        self.waits = max(0, self.waits - 27 - len(case.entries))        # what our bridge has not used by then
        back = min(self.most, (self.ROOM - self.waits) // 4)
        self.waits += 4 * back
        lamps = b"".join(bytes([ord("W"), self.lamp + i, 1 + (self.name >> i & 1)]) for i in range(self.LAMPS))
        self.port.write(lamps + command(case, self.pins, self.begin, back))
        self.flying.append((case, back))
        while len(self.flying) > self.AHEAD:
            self.land()

    def land(self):
        """an answer of a case, whose letters also show that no byte of a case before got lost"""
        case, back = self.flying[0]
        end = self.LAMPS + places(case, self.begin, back)[2]
        got = self.port.read(end, self.port.wait + 20 * len(case.entries) / self.b.baud)
        parts = split(got[self.LAMPS:], case, self.begin, back)
        if got[:self.LAMPS] != b"W" * self.LAMPS or not parts:
            return self.mend(len(got), end)
        self.flying.popleft()
        self.tell(parts[0])
        self.last = case, parts[1]
        self.name = parts[1][0][1] & 15 if len(parts[1]) > 1 else 0

    def mend(self, got, end):
        """bytes got lost, so a last case and all on their way play again, and none of these has counted yet"""
        self.torn += 1
        again = [case for case, _ in ([self.last] if self.last else []) + list(self.flying)]
        self.r.log("serial line lost bytes,", got, "of", end, "came, so", len(again), "devices play again")
        if self.torn > self.TORN:
            raise line.Lost(f"serial line lost bytes {self.torn} times")
        self.last = None
        self.safe(self.awake, self.ready)
        for case in again:
            self.send(case)

    def tell(self, raw):
        """counts a last case and writes one line about it, now that we know what our chip heard"""
        if not self.last:
            return
        (case, words), self.last = self.last, None
        row, got = case.row, answer(case, words)
        want = row["others"].get(self.late, row)
        kind, same = row["kind"], all(got[k] == want[k] for k in SAME)
        changes = heard(raw, case)
        pads = delays(case, changes, self.seen)
        self.seen = self.seen if pads == "other" else pads
        self.count["changes", pads] += len(changes)
        self.count.update([(kind, "devices"), (kind, got["verdict"]), (kind, "equal" if same else "different"), ("pads", pads),
                           ("time", "equal" if got["ms"] == want["ms"] else "other")])
        self.r.log(*(row[k] for k in KEY), case.sum, got["verdict"], got["ms"] or "none", got["words"], got["told"],
                   "equal" if same else "different", pads)
        if not same:
            self.odd.append(case)
            both = len(crowded(case))
            self.count[kind, "crowded"] += both > 0
            self.r.log("different, simulation has", *(want[k] or "none" for k in ANSWER), "and words here", *(f"{i}:{w:x}" for i, w in words))
            self.r.log("both first pins move at once on", both, "clocks, levels here", *(f"{t} {v:x}" for t, v in changes))

    def end(self):
        """last answers, then a few cases which differed play once more with all of their changes in our log"""
        while self.last or self.flying:
            while self.flying:
                self.land()
            raw = self.record(self.most)
            if raw is None:
                self.mend(0, 0)
            else:
                self.tell(raw)
        for case in self.odd[:10]:
            self.safe(lambda: self.once_more(case))

    def alone(self, case):
        """one case with nothing else on its way, behind as many recorded changes as others, so our chip starts in time"""
        end = places(case, self.begin, self.most)[2]
        return split(self.b.ask(command(case, self.pins, self.begin, self.most), end, self.port.wait + 20 * len(case.entries) / self.b.baud),
                     case, self.begin, self.most)

    def once_more(self, case):
        """a second play, with all levels in our log which our bridge heard and a last 512 changes on our chip's own tape"""
        parts = self.alone(case)
        raw = self.record(self.r.few(MOST, 400))
        if not parts or raw is None:
            raise line.Lost("our serial line lost a byte")
        self.b.stop()
        words = self.b.read(0x200, self.r.few(512, 64))
        self.r.log("once more", *(case.row[k] for k in KEY), "words", *(f"{i}:{w:x}" for i, w in parts[1]),
                   "levels", *(f"{t} {v:x}" for t, v in heard(raw, case)))
        self.r.log("tape of our chip, next word", self.b.status()["tape"] & 511, "words", *(f"{w or 0:04x}" for w in words))

    def record(self, most):
        """changes our recorder saw since a last case began, or none if bytes got lost"""
        self.port.write(b"ND" + most.to_bytes(2, "big") + b"L")
        got = self.port.read(11 + 4 * most, self.port.wait + 40 * most / self.b.baud)
        whole = len(got) == 11 + 4 * most and got[2 + 4 * most:3 + 4 * most] == b"D"
        return got[2:2 + 4 * min(most, int.from_bytes(got[:2], "big"))] if whole else None

    def total(self, column):
        return sum(self.count[kind, column] for kind in readers.Nine.kinds)

    def table(self):
        """a row for each protocol and one for all"""
        columns = ["devices", "right", "no name", "wrong", "equal", "different", "crowded"]
        kinds = [k for k in readers.Nine.kinds if self.count[k, "devices"]]
        return [["protocol", *columns], *([k, *(f"{self.count[k, c]:,}" for c in columns)] for k in kinds),
                ["all", *(f"{self.total(c):,}" for c in columns)]]


def lines(table):
    """a table as lines of text, names on their left and numbers on their right"""
    wide = [max(map(len, column)) for column in zip(*table)]
    return ["  ".join([row[0].ljust(wide[0]), *(v.rjust(w) for v, w in zip(row[1:], wide[1:]))]) for row in table]
