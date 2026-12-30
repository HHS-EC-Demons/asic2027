# SPDX-License-Identifier: Apache-2.0
"""two of our chips inside one fpga speak drawn protocols with each other, each on a clock of its own

tools/describe.py writes two programs from each description, for a controller and a device, and a host on each side compares
all words, web/pair.js holds a same conversation in a browser
"""

import collections
import csv
import functools
import hashlib
import random
import re
import traceback
import types

import asm
import describe
import frames
import line
from lines import Limit
from sheet import Mistake, Sheet

SEED = "f0ebcb8c1cecf41385ffd8e2b34037549fad5b035d2374b947ac23c2adcc5cb6"      # drand's round 35220987, see docs/invented.md
DRAWN = 1000                        # protocols in a draw
KHZ = 60000, 60000 * 170 / 171      # clocks of both chips
TURNS = 4                           # exchanges in each protocol
STEP = 17000                        # clocks between two edges while we compare both clocks
STOPPED = "stopped"                 # our compiler names a limit in place of a program
SHOWN = 294                         # a short protocol for a figure
PLACES = 64                         # words of memory an answer can read
ROOM = 16                           # words a queue holds
OURS = asm.AsmError, Mistake, ArithmeticError, AssertionError, AttributeError, LookupError, StopIteration, TypeError, ValueError

# pins of this bitstream, all end inside, see pair/mate.v
JOINED, REST, TURN = range(38, 42), range(42, 46), range(46, 50)
SELECT, DATA, CLOCK, BACK, AWAKE, FOUGHT = range(50, 56)


# ---- what both sides say, each field by its name with a list of its words

def times(f, known):
    if not f.times:
        return 1
    return (known[f.times[0]][0] if f.times[0] else 0) + f.times[1]


def request(s, rnd, turn):
    """any request, a first one with fewest words and a second one with most"""
    sent, counts = {}, {f.times[0] for f in s.send + s.reply if f.times}
    for f in s.send:
        if f.name:
            edge = f.value if f.value is not None else (f.low, f.high)[turn] if f.name in counts and turn < 2 else None
            sent[f.name] = [rnd.randint(f.low, f.high) if edge is None else edge for _ in range(times(f, sent))]
    return sent


def value(expr, field, place):
    v = 0
    for op, term in expr:
        if isinstance(term, tuple):
            term = field(term[1]) if term[0] == "field" else place(value(term[1], lambda name: field(name, 0), None))
        v = v + term if op == "+" else v - term if op == "-" else v ^ term
    return v


def reply(s, sent, memory):
    """what an answer to this request has to be"""
    out = {}
    for f in s.reply:
        if f.name:
            wide, all_ = f.bits > 16, out.setdefault(f.name, [])
            for i in range(times(f, sent)):
                all_.append(f.mask & value(
                    f.expr, lambda name, i=i: sent[name][i if i < len(sent[name]) else 0],
                    lambda at, i=i: memory[(at + i * (1 + wide)) % PLACES] + (memory[(at + 2 * i + 1) % PLACES] << 16) * wide))
    return out


def told(fields, values):
    """words of a frame which pass a host, while constants and checks stay on our chip"""
    all_ = [(f, v) for f in fields if f.name and (f.times or f.value is None) for v in values[f.name]]
    return [h for f, v in all_ for h in ((v & 0xFFFF, v >> 16) if f.bits > 16 else (v,))]


def widest(s):
    """units of a longest bit, with its part of all which stands around a character"""
    a, b, c, d = s.pulse if s.pulse else (1, 0, 0, 0)
    return (s.char + 2 + s.stop) / s.char if s.char else max(a + b, c + d)


def seconds(s):
    """no exchange takes longer, even with as many bits as a code may stuff in"""
    bits = sum((f.bits + 1) * (s.words(f)[1] if f.times else 1) for f in s.send + s.reply)
    return (2 * bits * widest(s) + 200 + 2 * s.gap + 2 * s.after[1]) / s.rate


# ---- both chips behind one bridge

def show(pin, what):
    return bytes([ord("W"), pin, line.SHOW[what]])


class Side(line.Bench):
    """host port of one chip"""

    def __init__(self, both, second):
        super().__init__(both.port)
        self.both = both
        self.way = bytes([ord("I"), line.WIRE["ui5"], line.HEAR["high" if second else "bridge"]]) + \
            show(SELECT, "frame cs" if second else "high") + \
            bytes([ord("I"), line.WIRE["frame miso"], BACK if second else line.HEAR["bridge"]])

    def frame(self, data, wait=None, before=b""):
        """a frame for this chip, right behind some commands of one letter"""
        way = b"" if self.both.at is self else self.way
        self.both.at, n = None, len(way) // 3 + len(before)
        got = self.ask(way + before + b"S" + len(data).to_bytes(2, "big") + bytes(data), n + len(data), wait)
        if got[:n] != way[::3] + before:
            raise line.Lost(f"our bridge answered {got[:n]}, press reset and start again")
        self.both.at = self
        return got[n:]

    def load(self, prog, poly):
        self.send([0x10, 0, 0], [h for w in prog.code for h in (w & 0xFFFF, w >> 16)])
        for at, v in prog.data.items():
            self.write(at, [v])
        self.polynomial(0, poly)

    def took(self):
        """our program has all words we gave to queue 0"""
        return not self.status()["queues"] & 1


class Both:
    """our bridge, both chips, and four wires which join these inside our fpga"""

    TORN = 20                   # times this serial line may lose bytes

    def __init__(self, bench, log):
        self.b, self.port, self.log, self.at, self.torn = bench, bench.port, log, None, 0
        self.sides = Side(self, False), Side(self, True)
        self.ready()

    def safe(self, step):
        """what a step gives, once more from its start if this serial line loses a byte"""
        while True:
            try:
                return step()
            except line.Lost as e:
                self.torn += 1
                self.log("once again,", e)
                if self.torn > self.TORN:
                    raise
                self.b.hello([self.b.baud])
                self.ready()

    def ready(self):
        self.at = None
        self.b.free()
        for i, pin in enumerate(JOINED):
            self.b.join(f"uio{i}", pin)
        for pin in TURN:
            self.b.show(pin, "low")
        self.b.show(DATA, "frame mosi")
        self.b.show(CLOCK, "frame sck")
        for pin in (*REST, SELECT, AWAKE, FOUGHT):
            self.b.show(pin, "high")
        self.b.play(noise(2, 2))
        self.b.hear("ui0", "play0")         # so our recorder tells when our player turns a wire

    def fresh(self, levels=(1, 1, 1, 1)):
        """both chips begin anew, each joined wire rests at its level, and our recorder starts"""
        self.at = None
        said = [show(AWAKE, "low"), b"X", *(show(pin, "high" if v else "low") for pin, v in zip(REST, levels)),
                show(FOUGHT, "high"), show(AWAKE, "high"), show(FOUGHT, "low"), b"A"]
        if self.b.ask(b"".join(said), len(said)) != bytes(c[0] for c in said):
            raise line.Lost("our bridge lost a command, press reset and start again")

    def fought(self):
        """1 if both chips drove one wire apart since they began"""
        return self.b.levels() >> FOUGHT & 1

    def player(self, entries):
        """gives our player these entries and starts none"""
        n = len(entries) // 3
        if self.b.ask(b"P" + n.to_bytes(2, "big") + entries, 1) != b"P":
            raise line.Lost("our player took no entries, press reset and start again")

    def clocks(self, edges):
        """clocks of our first chip while our second one counts as many of its own, by falls it makes on a joined wire"""
        self.fresh()
        two = self.sides[1]
        two.load(asm.assemble(f"wire out=uio0\nmov p, {STEP}\nmov q, {STEP}\nloop: do 1 {{ p: d0 ; q: d1 }}\njmp loop"), 0)
        two.start()
        self.port.sleep(2 * STEP * (edges + 1) / KHZ[1] / 1000)
        rec = self.b.recorded(2 * edges + 1)
        falls = [t for (t, v), (_, was) in zip(rec[1:], rec) if was & ~v & 1]
        if len(falls) < 2:
            self.log("our second chip has", {k: hex(v or 0) for k, v in two.status().items()}, "and all pins", hex(self.b.levels()))
            raise line.Lost("our second chip moved no wire, press reset and start again")
        return falls[-1] - falls[0], 2 * STEP * (len(falls) - 1)


def noise(first, clocks):
    """entries for our player, wire 0 is high for so many clocks after so many others"""
    out = []
    for n, level in ((first, 0), (clocks, 1), (2, 0)):
        while n:
            part = n if n < 1 << 20 else min(n - 2, (1 << 20) - 1)      # an entry lasts 2 clocks at least
            out.append((part << 4 | level).to_bytes(3, "big"))
            n -= part
    return b"".join(out)


def scaled(text, khz):
    """this description for a chip on another clock, as our compiler counts clocks of 60 mhz"""
    return re.sub(r"(?m)^(rate\s+)(\d+)", lambda m: f"{m[1]}{round(int(m[2]) * KHZ[0] / khz)}", text)


# ---- one conversation

class Talk:
    """a protocol with a program on each chip, one of a controller and one of a device"""

    def __init__(self, both, text, rnd, turned):
        """raises Limit where our compiler stops, a controller is on our second chip if turned"""
        self.both, self.port, self.rnd, self.words = both, both.port, rnd, 0
        s = self.s = Sheet(text)
        # a protocol which bears how far both clocks are apart has both programs for 60 mhz
        clocks = KHZ if 1 - KHZ[1] / KHZ[0] > s.error else KHZ[:1] * 2
        self.programs = [describe.write(scaled(text, clocks[side]), role)[1:]
                         for side, role in ((turned, "controller"), (not turned, "device"))]
        self.one, self.two = both.sides[turned], both.sides[not turned]
        first = request(s, random.Random(0), 1)
        self.free = not told(s.send, first)         # no word of its host starts an exchange, so our controller goes on alone
        # such a controller stops at a full queue, and without a clock wire it gives words of an exchange before its select ends, so
        # its queue then has room for these words, and select tells where a next exchange begins
        self.goes_on = self.free and bool(s.select) and s.code != "clock"
        self.full = ROOM - (1 + len(told(s.reply, reply(s, first, [0] * PLACES))) if self.goes_on else 0)
        self.memory = [rnd.randrange(1 << 16) for _ in range(PLACES)]
        self.wait = 2 * seconds(s) + 10 * self.port.gap
        self.ends = (2 * widest(s) + (s.select[2] if s.select else 0)) / s.rate     # last level changes of an exchange came by then
        self.sent = self.seen = None

    def begin(self):
        s = self.s
        rest = {"select": bool(s.select) and not s.select[0], "clock": s.rest, "data": s.rest, "back": s.rest}
        self.both.fresh([rest[w] for w in s.wires] + [True] * (4 - len(s.wires)))
        self.two.write(0, self.memory)
        self.one.load(*self.programs[0])
        self.two.load(*self.programs[1])
        self.two.start()
        self.port.sleep(2 * s.gap / s.rate)         # wires rest before a first frame
        if self.free:
            self.one.push(1, [99] * self.full)
        self.one.start()

    def request(self, n):
        return request(self.s, self.rnd, n)

    def say(self, sent, before=b"A"):
        """one exchange behind these commands, gives 0, 1 or 2 of our controller, words it got, and both sides as they should be"""
        due, dues = told(self.s.reply, reply(self.s, sent, self.memory)), told(self.s.send, sent)
        parts = [dues[i:i + ROOM] for i in range(0, len(dues), ROOM)]
        for i, part in enumerate(parts):
            start = self.port.now()
            while i and not self.one.took() and self.port.now() - start < self.wait:
                self.port.sleep(self.port.gap / 10)
            last = i == len(parts) - 1
            self.one.frame([0x40] + [b for w in part for b in w.to_bytes(2, "big")], before=before if last else b"")
        if self.free:
            self.port.sleep(seconds(self.s))
            self.seen = self.once(self.both.b.recorded())       # before a free place in its queue lets our controller go on
            self.one.drain(1, self.full)
        state = (self.one.drain(1, 1, self.wait) or [None])[0]
        got = self.one.drain(1, len(due)) if state == 0 else []
        self.words += len(due) + len(dues)
        return state, got, due, dues or [0]

    def turn(self, n):
        """a right exchange, or what went wrong"""
        if self.free and self.sent:
            self.begin()
        self.sent = self.request(n)
        state, got, due, dues = self.say(self.sent)
        heard = self.two.drain(1, len(dues))
        if state:
            return f"our controller says {STATES.get(state, state)}, our device heard {heard} of {dues}"
        if state is None:
            return f"our controller says nothing, our device heard {heard} of {dues}"
        more = [] if self.free else self.one.pull(1, 1) + self.two.pull(1, 1)
        if (heard, got, more) != (dues, due, []):
            return f"sent {dues}, heard {heard}, answer {got} in place of {due}, words left {more}"
        return ""

    def once(self, seen):
        """changes until a first select has ended, if our controller has begun a next exchange"""
        i = self.s.wires.index("select") if self.goes_on else 0
        ends = [k for k, ((_, v), (_, was)) in enumerate(zip(seen[1:], seen), 2) if (v ^ was) >> i & 1]
        return seen[:ends[1]] if self.goes_on and len(ends) > 1 else seen

    def levels(self):
        """what our recorder heard of a last exchange, from its rest before to its rest behind"""
        if self.free:
            return self.seen
        self.port.sleep(self.ends)
        return self.both.b.recorded()

    def read(self, seen, sheet=None):
        """what is wrong with levels of our last exchange, by a reader apart from our compiler"""
        s = sheet or self.s
        try:
            return frames.wrong(s, self.sent, reply(s, self.sent, self.memory), seen, KHZ[0])
        except OURS as e:
            return f"{BROKEN}, {type(e).__name__}, {e}"


# ---- all of them

BROKEN = "an error of our own script"
STATES = {1: "broken answer", 2: "no answer"}
CODES = {"clock": "clocked", "uart": "async characters", "pulse": "pulse width or distance", "manchester": "Manchester",
         "plain": "plain levels", "biphase": "biphase", "flip": "flips"}       # as in docs/invented.md
Row = collections.namedtuple("Row", "number code verdict levels programs limit")      # of pair.csv
Once = collections.namedtuple("Once", "verdict why exchanges words apart levels planted noticed programs", defaults=(0, 0, 0, "none", 0, 0, ""))


def protocols(source, seed):
    """two functions from words of invented/draw.py, since draw.py here makes pictures, one gives text of protocol n and one a
    sheet with a mistake in what our controller, or our device, has to hear, and a kind of this mistake"""
    draw = types.ModuleType("protocols")
    exec(compile(source, "invented/draw.py", "exec"), draw.__dict__)

    def spoiled(n, role):
        other, kind = draw.spoil(draw.draw(seed, n), role, draw.Dice(f"{seed}/{n}/{role}"))
        try:
            return Sheet(draw.text(other)), kind
        except Mistake:         # flip takes no lead whose first bit stays level, but a wrong copy may have one
            sheet = Sheet(draw.text({**other, "kind": [1 - other["kind"][0]]}))
            sheet.kind = str(other["kind"][0])
            return sheet, kind

    return lambda n: draw.text(draw.draw(seed, n)), spoiled


def rows(text):
    return {int(r["number"]): Row(**r) for r in csv.DictReader(text.splitlines())}


def foretold(n, text):
    """a row of pair.csv, all a compiler can say before a play, where a protocol with both programs has to work"""
    code = re.search(r"(?m)^code +(\w+)", text)[1]
    nobody = types.SimpleNamespace(port=types.SimpleNamespace(gap=0), sides=(None, None))
    try:
        return Row(str(n), code, "works", "right", summed(Talk(nobody, text, random.Random(0), n % 2).programs), "")
    except Limit as e:
        return Row(str(n), code, STOPPED, "none", "", str(e))


def summed(programs):
    """a short sum of both programs with their data words and polynomials"""
    return hashlib.sha256(repr([(p.code, sorted(p.data.items()), poly) for p, poly in programs]).encode()).hexdigest()[:6]


class Play:
    """protocols of one draw, with a line for each in our raw log, which begins with new if no simulation has played this draw"""

    def __init__(self, run, both, source, seed, known=None):
        """known are verdicts of pair.csv, which our compiler foretells"""
        self.r, self.both, self.known, self.base = run, both, known or {}, run.rnd.randrange(1 << 32)
        self.old = known is not None
        self.name, self.log = ("old draw", run.log) if self.old else ("new draw", functools.partial(run.log, "new"))
        self.text, self.spoiled = protocols(source, seed)
        self.wrong, self.off, self.late, self.count, self.limits = [], [], [], collections.Counter(), collections.defaultdict(list)
        self.numbers = self.chosen(run.numbers)
        self.log("protocols drawn from", seed)

    def talk(self, n):
        return Talk(self.both, self.text(n), random.Random(f"{self.base} {n}"), n % 2)

    def once(self, n):
        """protocol n from a reset to a verdict"""
        try:
            talk = self.talk(n)
        except Limit as e:
            return Once(STOPPED, str(e))
        copies = [(kind, role, sheet) for role in ("controller", "device") for sheet, kind in [self.spoiled(n, role)]]
        off, fair = "", copies
        talk.begin()
        for turn in range(TURNS):
            why = talk.turn(turn)
            if why:
                self.levels(n, self.r.b.recorded(self.r.few(500, 100)))
                for name, side in (("controller", talk.one), ("device", talk.two)):
                    self.log(n, name, {k: hex(v or 0) for k, v in side.status().items()}, "words left", side.pull(1))
                return Once("wrong", f"in exchange {turn + 1}, {why}", turn, talk.words, self.both.fought(), programs=summed(talk.programs))
            seen = talk.levels()
            why = "" if off else talk.read(seen)
            if why:
                off = f"in exchange {turn + 1}, {why}"
                self.levels(n, seen)
            fair = [c for c in fair if (talk.read(seen, c[2]) or BROKEN).startswith(BROKEN)]
        if fair:
            self.log(n, "a mistake stayed unnoticed,", *(f"{kind} for our {role}" for kind, role, _ in fair))
        return Once("works", off, TURNS, talk.words, self.both.fought(), "wrong" if off else "right", len(copies),
                    len(copies) - len(fair), summed(talk.programs))

    def levels(self, n, seen):
        self.log(n, "levels", *(f"{t} {v & 15:x}" for t, v in seen))

    def tried(self, n):
        """a verdict for protocol n whatever happens, except if this board is gone"""
        try:
            return self.both.safe(lambda: self.once(n))
        except OURS as e:
            self.log(n, traceback.format_exc())
            return Once("wrong", f"{BROKEN}, {type(e).__name__}, {e}")

    def play(self, n):
        a = self.tried(n)
        code, known = re.search(r"(?m)^code +(\w+)", self.text(n))[1], self.known.get(n)
        self.count.update({(code, "drawn"): 1, (code, a.verdict): 1, (code, "exchanges"): a.exchanges, (code, "words"): a.words,
                           (code, "levels"): a.levels == "right", "apart": a.apart, "planted": a.planted, "noticed mistakes": a.noticed})
        same = known and (known.verdict, known.levels, known.programs) == (a.verdict, a.levels, a.programs)
        self.count["same"] += bool(same)
        self.log(n, code, a.verdict, "exchanges", a.exchanges, "words", a.words, "driven apart", a.apart, "levels", a.levels,
                 "noticed", a.noticed, "of", a.planted, "programs", a.programs or "none",
                 "as foretold" if same else f"but foretold {known.verdict} {known.levels} {known.programs or 'none'}"
                 if known else "not foretold", *(["because", a.why] if a.why else []))
        if a.verdict == STOPPED:
            self.limits[re.sub(r"\d+(\.\d+)?", "N", a.why)].append(n)
        if a.verdict == "wrong":
            self.wrong.append(n)
        if a.levels == "wrong":
            self.off.append(n)

    def chosen(self, words):
        """numbers such as 3,17 or a part such as 1/4 of all, where a simulation has a few in place of all"""
        if words and "/" not in words:
            return [int(n) for n in words.split(",")]
        part, parts = map(int, (words or "1/1").split("/"))
        return list(range(DRAWN) if self.r.real else self.short())[part - 1::parts]

    def again(self):
        """protocols with wrong words or levels once more with same words, ten at most"""
        for n in (self.wrong + self.off)[:10]:
            a = self.tried(n)
            self.log(n, "once more", a.verdict, "exchanges", a.exchanges, "levels", a.levels, a.why)

    def short(self):
        """for a simulation a fast protocol of each code, with and without answers and a second program, and a stopped one"""
        kinds = collections.defaultdict(list)
        for n in range(DRAWN):
            s = Sheet(self.text(n))
            kinds[s.code, bool(s.reply), s.error < 0.01].append((seconds(s), n))
        out, stops = [], []
        for some in kinds.values():
            for _, n in sorted(some):
                try:
                    self.talk(n)
                except Limit:
                    stops.append(n)
                else:
                    out.append(n)
                    break
        return sorted(out + stops[:1])

    def show(self, n):
        """one exchange of a protocol with a clock in our log, from which draw.py makes a figure"""
        def once():
            talk = self.talk(n)
            talk.begin()
            sent = talk.request(TURNS)
            state, got, due, dues = talk.say(sent)
            seen = self.r.b.recorded(self.r.few(1000, 300))
            return talk, sent, seen, (state, got, talk.two.drain(1, len(dues))) == (0, due, dues)

        talk, sent, seen, right = self.both.safe(once)
        s, at, parts = talk.s, 0, []
        for frame, values in ((s.send, sent), (s.reply, reply(s, sent, talk.memory))):
            for f in frame:
                bits = f.bits + (s.parity is not None)
                parts += [at, at + bits, f"{f.name}={values[f.name][0]}" if f.name else "check"]
                at += bits
            at += s.after[0]
        self.log("shown protocol", n, "right" if right else "wrong", "clocks for a bit", round(KHZ[0] * 1000 / s.rate, 3), "wires", *s.wires)
        self.log("shown parts", *parts)
        self.log("shown levels", *(f"{t} {v & 15:x}" for t, v in seen))

    # ---- a wire turned for as long as one bit

    def harm(self, n):
        try:
            self.both.safe(lambda: self.damaged(n))
        except OURS:
            self.log(n, traceback.format_exc())
            self.late.append(n)

    def damaged(self, n):
        """one exchange with a turned wire, if each frame of this protocol has a check and a host starts each exchange"""
        if n in self.wrong:
            return
        s = Sheet(self.text(n))
        if any(all(f.name for f in frame) for frame in (s.send, s.reply) if frame):
            return
        try:
            talk = self.talk(n)
        except Limit:
            return
        if talk.free:
            return
        self.both.player(noise(2, 2))                   # first time all is right, and our player only marks a moment
        talk.begin()
        sent = talk.request(TURNS)
        state, got, due, dues = talk.say(sent, b"AG")
        seen = self.r.b.recorded(self.r.few(4096, 2000))
        heard = talk.two.drain(1, len(dues))
        if (state, got, heard) != (0, due, dues):
            self.log(n, "wrong before any damage, controller says", state, "device heard", heard, "of", dues, "answer", got, "of", due)
            self.late.append(n)
            return
        mark = next(t for t, v in seen if v >> 8 & 1)
        moves = [[t - mark for (t, v), (_, was) in zip(seen[1:], seen) if t > mark and (v ^ was) >> i & 1] for i in range(4)]
        wires = [i for i, role in enumerate(s.wires) if role in ("data", "back") and moves[i]]
        if not wires:
            return                                      # all bits of this exchange are like a wire at rest
        long = max(some[-1] for some in moves if some) / KHZ[0] / 1000      # a device tells its words behind its whole answer
        wire = talk.rnd.choice(wires)
        moves = moves[wire]
        at, bit = talk.rnd.randint(moves[0], moves[-1]), max(2, round(KHZ[0] * 1000 / s.rate))
        self.both.player(noise(2 + at, bit))
        self.r.b.show(TURN[wire], "play0")
        state, got, due, dues = talk.say(sent, b"AG")
        heard = talk.two.drain(1, len(dues), long + talk.ends + self.r.port.gap / 10) + talk.two.pull(1)
        self.r.b.show(TURN[wire], "low")
        bad = state == 0 and got != due or heard not in ([], dues)
        what = "wrong word" if bad else "no harm" if state == 0 and heard else "noticed"
        after = talk.turn(TURNS + 1)
        self.log(n, "damaged,", s.wires[wire], "turned after", at, "of", moves[-1], "clocks for", bit, "controller says", state,
                 "device heard", heard, "of", dues, "answer", got, "of", due, what, "and then", after or "right")
        self.count.update({"damaged": 1, what: 1, "goes on": not after})

    # ---- what came of all

    def total(self, column):
        return sum(self.count[code, column] for code in CODES)

    def right(self):
        """all of this draw played as foretold, or without one fault if nobody has seen these before"""
        fine = self.count["same"] == len(self.numbers) if self.old else not self.wrong and not self.off
        return fine and self.total("drawn") == len(self.numbers) and not self.late and not self.count["apart"]

    def said(self):
        """one line for whoever reads a result"""
        parts = [f"{self.total('works'):,} of {len(self.numbers):,} protocols work", f"{self.total('wrong'):,} wrong",
                 f"{self.total(STOPPED):,} stopped by our compiler", f"{len(self.numbers) - self.total('drawn'):,} not reached",
                 f"{self.total('levels'):,} with right levels", f"{self.count['apart']:,} with a wire driven apart",
                 *([f"{self.count['same']:,} as foretold"] if self.old else []),
                 f"{self.count['damaged']:,} damaged messages", f"{self.count['wrong word']:,} with a wrong word"]
        return ", ".join(parts)

    def report(self):
        """all protocols which stopped, went wrong or were not reached, then what came of damaged messages"""
        n, count, rest = self.count["damaged"], self.count, self.numbers[self.total("drawn"):]
        return [*(f"{len(some)} stopped, {why}, {' '.join(map(str, some))}" for why, some in self.limits.items()),
                *([f"{len(rest):,} not reached, from {rest[0]} to {rest[-1]}"] if rest else []),
                *(f"{what} {' '.join(map(str, some))}" for what, some in (
                    ("wrong", self.wrong), ("wrong levels", self.off), ("right until a later exchange", self.late)) if some),
                f"a reader apart from our compiler finds levels of {self.total('levels'):,} protocols right in all exchanges, and "
                f"notices {count['noticed mistakes']:,} of {count['planted']:,} mistakes we planted into copies of their descriptions",
                *([f"of {n:,} damaged messages {count['noticed']:,} were noticed, {count['no harm']:,} did no harm and "
                   f"{count['wrong word']:,} gave a wrong word, and {count['goes on']:,} times a next exchange was right"] if n else [])]

    def table(self):
        """a row for each code and one for all"""
        columns = ["drawn", "works", "wrong", STOPPED, "exchanges", "words", "levels"]
        return [["code", *columns[:-1], "levels right"], *([name, *(f"{self.count[code, c]:,}" for c in columns)] for code, name in CODES.items()),
                ["all", *(f"{self.total(c):,}" for c in columns)]]
