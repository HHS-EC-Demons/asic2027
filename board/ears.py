# SPDX-License-Identifier: Apache-2.0
"""our chip hears two strangers speak an unknown language on a board, and then takes each side of this language itself

learn/tracks.py knows each true language, and our player makes levels of both strangers from there. our chip records these with
learn/ear.s, and this host reads its words over our serial line. a talk which is too fast for this line plays again and again, while
our chip records it with board/window.s and stops a little later each time. learn/learn.py, a process of its own, gets words of our tape
and nothing else, and writes a description. our compiler makes two programs from these lines alone, and our chip plays both against our
player
"""

import base64
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib

import asm
import line

SEED = "practice"       # of a draw of our own
DRAWN = 1000            # languages of a draw
ROLES = "controller", "device"
ORDER = "learned", "one side", "gave up", "wrong", "broken", "stopped"      # verdicts as in learn/run.py
FILES = ["learn/ear.s", *(f"learn/{n}.py" for n in (
    "bits", "checks", "clocked", "cut", "ends", "exam", "frame", "learn", "levels", "ours", "rule", "run", "talk", "tape", "timed",
    "tracks", "turned", "turns", "wires")), "invented/draw.py", "invented/run.py",
    *(f"tools/{n}.py" for n in ("asm", "describe", "lines", "sheet"))]

BYTE = 600              # clocks a byte takes on our serial line
CHUNK = 48              # most words our host reads at once
CYCLE = 150             # bytes which come back in one cycle at least, so marks are 1.5 to 1.8 ms apart
AHEAD = 6               # cycles which wait in our bridge, whose memory holds 2,048 bytes, so a busy computer does no harm
FULL = 511              # level changes our tape holds
LOOK = 64               # words after which our host knows whether this line is slow
SLOW = 1350             # clocks of a shortest level, from here on silence may last longer than our tape counts, so our host marks time
AWAY = 15               # levels of ui0 to ui3, which nobody moves, a look there and back marks time
BACK = 5                # clocks such a look takes at most
TICK = 50000            # clocks between two looks away in board/window.s
LEAD = 2430             # clocks from a start of our player until board/window.s begins to count
QUEUE = 16              # words a queue of our chip holds
KNOWN = 24              # words of an earlier recording which our host reads once more
TRIES = 5               # times a part plays until all its words arrive
LEARNERS = 3            # processes which learn while our board plays on
LIMIT = 300             # seconds a learner may take, as in learn/run.py
TORN = 20               # times our serial line may lose a byte
OUT = 28                # first of four pins which end inside our fpga and show what our chip drives
HOST = {"byte": BYTE + 1, "cycle": CYCLE, "ahead": AHEAD, "chunk": CHUNK, "full": FULL - 1, "slow": SLOW, "look": LOOK}


class Broken(Exception):
    """a fault of our own scripts"""


class Torn(Exception):
    """words of our tape got lost"""


class Slow(Exception):
    """a line on which our host has to mark time"""


# ---- processes ----
def unpacked(asset, folder):
    """our learner and our judge as files again, since each runs as a process of its own"""
    for name in FILES:
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(asset(name.replace("tools/", "")))
    return folder


class Truth:
    """a process which knows true languages, with a line of json for each question and each answer"""

    def __init__(self, root, env):
        self.run = subprocess.Popen([sys.executable, "-u", os.path.join(root, "learn", "tracks.py"), "serve"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True, env=env)

    def post(self, do, **q):
        self.run.stdin.write(json.dumps({"do": do, **q}) + "\n")
        self.run.stdin.flush()

    def take(self):
        said = self.run.stdout.readline()
        if not said:
            raise Broken("a process of our judge ended")
        said = json.loads(said)
        if "broken" in said:
            raise Broken(said["broken"])
        return said

    def ask(self, do, **q):
        self.post(do, **q)
        return self.take()

    def close(self):
        self.run.kill()
        self.run.wait()


class Learner:
    """a process of its own, which gets words of our tape and nothing else"""

    def __init__(self, root, env, words):
        self.file = tempfile.NamedTemporaryFile("w", suffix=".txt")
        self.file.write("\n".join(words) + "\n")
        self.file.flush()
        self.start = time.monotonic()
        self.run = subprocess.Popen([sys.executable, os.path.join(root, "learn", "learn.py"), self.file.name], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, env=env, preexec_fn=lambda: os.nice(5))

    def over(self):
        return self.run.poll() is not None

    def said(self):
        """a description or a reason"""
        try:
            text = self.run.communicate(timeout=max(1, self.start + LIMIT - time.monotonic()))[0]
        except subprocess.TimeoutExpired:
            self.close()
            raise Broken(f"our learner took more than {LIMIT} seconds") from None
        self.file.close()
        if not self.run.returncode:
            return text, ""
        why = text.strip("# \n")
        if not why:
            raise Broken(f"our learner ended with {self.run.returncode}")
        return None, why

    def close(self):
        self.run.kill()
        self.run.wait()


# ---- words of our tape ----
def clocks_of(word):
    return (word & 0x7FF) << 6 if word & 0x800 else word & 0x7FF


def shortest(words):
    """fewest clocks any wire kept a level"""
    now, since, least, was = 0, [None] * 4, 1 << 30, words[0] >> 12
    for w in words[1:]:
        now += clocks_of(w)
        for i in range(4):
            if (w >> 12 ^ was) >> i & 1:
                if since[i] is not None:
                    least = min(least, now - since[i])
                since[i] = now
        was = w >> 12
    return least


def cleaned(words):
    """words without our own looks away where a wire moved meanwhile

    a look and its way back are two words. levels which stay as they were tell a look, and so does a next word right behind,
    unless all wires rose and a look came right after, or unless one wire rose and another one fell right behind"""
    soon = [w & 0xFFF < BACK for w in words] + [False, False]
    out, i = words[:1], 1
    while i < len(words):
        w, was = words[i], out[-1] >> 12
        if w >> 12 != AWAY or not soon[i + 1] or was != AWAY and words[i + 1] >> 12 == AWAY and soon[i + 2]:
            out.append(w)
            i += 1
            continue
        back = words[i + 1]
        moved = [1 << k for k in range(4) if (back >> 12 ^ was) >> k & 1]
        if not moved or len(moved) == 2 and (was ^ AWAY) in moved and (back >> 12 ^ AWAY) in moved:
            out += [w, back]
        else:                                                   # each wire moved during this look, nobody knows in which order
            for k, wire in enumerate(moved):
                was ^= wire
                out.append(was << 12 | (1 if k else w & 0xFFF))
        i += 2
    return out


def split(words):
    """words of each level change behind a first word, together with our own looks away right before it"""
    out, some, i = [], [], 1
    while i < len(words):
        if i + 1 < len(words) and words[i] >> 12 == AWAY and words[i + 1] >> 12 == words[i - 1] >> 12 and (words[i + 1] & 0xFFF) < BACK:
            some, i = some + words[i:i + 2], i + 2
        else:
            out.append(some + words[i:i + 1])
            some, i = [], i + 1
    return out


def near(a, b):
    """may two words tell one change, if our host looked away beside this change or one before"""
    return abs(clocks_of(a) - clocks_of(b)) <= 2 * BACK + 64 * bool((a | b) & 0x800)


def joined(talk, words, first, count, looked=False):
    """a talk so far, as a first word and then words of each change, with one more part, which begins with changes we have already"""
    some = split(words)
    if len(some) != count:
        raise Torn(f"our tape has {len(some)} of {count} level changes")
    talk = talk or [words[:1]]
    known = talk[1 + first:]
    for a, b in list(zip(known, some))[1:]:                     # a first one counts from where this part began
        if a[-1] >> 12 != b[-1] >> 12 or len(a) == len(b) == 1 and a != b and not (looked and near(a[0], b[0])):
            raise Torn("two parts differ where both have same changes")
    return talk + some[len(known):]


def line_of(talk):
    """a line for our learner, which never reads a last word, so this one comes twice"""
    return " ".join(f"{w:04x}" for some in talk + [talk[-1][-1:]] for w in some)


# ---- our board ----
def framed(*data):
    """a frame for our chip's host port, and how many bytes come back"""
    return b"S" + len(data).to_bytes(2, "big") + bytes(data), len(data)


def halves(words):
    return [b for w in words for b in (w >> 8 & 255, w & 255)]


class Ears:
    """our chip between our player and our recorder, first as a listener and then as one side of a language"""

    def __init__(self, b, log, ear):
        self.b, self.port, self.log, self.ear, self.lost, self.torn = b, b.port, log, ear, 0, 0
        self.ready()

    def ready(self):
        """what our chip drives on uio0 to uio3 goes to pins inside our fpga, where uio4 to uio7 hear this for our recorder"""
        self.b.free()
        for i in range(4):
            self.b.show(OUT + i, f"uio{i}")
            self.b.hear(f"uio{4 + i}", OUT + i)

    def safe(self, step):
        """what a step gives, once more from its start if our serial line loses a byte"""
        while True:
            try:
                return step()
            except line.Lost as e:
                self.torn += 1
                self.log("once again,", e)
                if self.torn > TORN:
                    raise
                self.b.hello([self.b.baud])
                self.ready()

    def load(self, entries):
        """a new reel for our player, which starts later"""
        self.port.write(b"P" + (len(entries) // 3).to_bytes(2, "big") + entries)
        if self.port.read(1, self.port.wait + 10 * len(entries) / self.b.baud) != b"P":
            raise line.Lost("our player took no entries")

    def code(self, words):
        self.b.send([0x10, 0, 0], [h for w in words for h in (w & 0xFFFF, w >> 16)])

    def asked(self, some):
        """commands which wait in our bridge behind some which only take time, so all distances in clocks are as in any other run"""
        some = [(b"V", 12)] * (sum(len(c) for c, _ in some) // 12 + 2) + some
        size = sum(n for _, n in some)
        self.port.write(b"".join(c for c, _ in some))
        got = self.port.read(size, self.port.wait)
        if len(got) < size:
            raise line.Lost(f"our bridge gave {len(got)} of {size} bytes")
        return got

    # ---- our chip listens ----
    def hear(self, reels):
        """a whole talk as our chip recorded it, in one line"""
        b, slow, talk = self.b, None, []
        b.reset()
        for i in range(4):
            b.hear(f"uio{i}", f"play{i}")
        b.hear("ui0", "high")
        self.code(self.ear.code)
        for reel in reels:
            self.load(bytes.fromhex(reel["play"]))
            for _ in range(TRIES):
                try:
                    look, pairs = slow is None, bool(slow)
                    words = self.again(reel["stops"], pairs, look) if reel["stops"] else self.part(reel["clocks"], pairs, look)
                    talk = joined(talk, cleaned(words) if pairs else words, reel["first"], reel["changes"], pairs)
                    break
                except Slow:
                    slow = True
                except Torn as e:
                    self.lost += 1
                    self.log("this part plays once more,", e)
            else:
                raise Broken(f"words got lost {TRIES} times")
            slow = bool(slow)
        return [line_of(talk)]

    def again(self, stops, pairs, look):
        """all words of a part which comes faster than our serial line takes these

        our player says this part again for each stop. our tape then holds 511 words, some of which we know already and which have to agree"""
        b, words = self.b, []
        for stop in stops:
            ticks, more = divmod(stop - LEAD, TICK)
            self.asked([(b"X", 1), framed(0x40, *halves([ticks, more, int(pairs)])), (b"G", 1), framed(0x60, *halves([self.ear.starts["window"]]))])
            self.port.sleep(stop / (b.khz * 1000))
            now = b.status()
            if now["alive"]:
                raise Torn("our tape stopped too late")
            end = len(words) + (now["tape"] - 1 - len(words) & 511)         # here lies a word which tells that our tape stopped
            low = max(0, len(words) - KNOWN, end + 1 - FULL)
            if low > len(words):
                raise Torn("our tape has a hole")
            at, n = low & 511, end - low
            got = b.read(0x200 + at, min(n, 512 - at)) + (b.read(0x200, at + n - 512) if at + n > 512 else [])
            if None in got:
                raise line.Lost("our chip gave no word of its tape")
            if got[:len(words) - low] != words[low:]:
                raise Torn("two recordings of same changes differ")
            words += got[len(words) - low:]
            if look and shortest(words) >= SLOW:
                raise Slow
            look = False
        return words

    def part(self, clocks, pairs, look):
        """all words of our tape while our player goes through one part

        our host sends its commands in cycles of a mark, a look and a read, and some cycles wait in our bridge, so marks come at even
        times whatever this computer does meanwhile. a word is safe once a later look finds at most 511 newer ones"""
        b, port = self.b, self.port
        b.reset()
        b.start()
        head = at = 1                   # a first mark of our program took word 0
        flight, words, last, first, sent, ended = collections.deque(), [], None, b"G", 0, False
        try:
            while flight or not ended or at < head:
                over = sent >= clocks           # our player is through once these cycles are
                if len(flight) < (1 if over else AHEAD):
                    n = min(CHUNK, head - at, 512 - (at & 511))
                    some = [framed(0x40, 0, int(pairs and not over)), framed(0x80, *bytes(21))]
                    if n:
                        some.append(framed(0x30, 2 + ((at & 511) >> 8), at & 255, *bytes(3 * n)))
                    size = len(first) + sum(k for _, k in some)
                    rest = 0 if over else max(0, -((size - CYCLE) // 12))
                    port.write(first + b"".join(c for c, _ in some) + b"V" * rest)
                    size += 12 * rest
                    flight.append((at, n, len(first), size, over))
                    first, at, sent = b"", at + n, sent + size * BYTE
                    continue
                start, n, skip, size, over = flight.popleft()
                raw = port.read(size, port.wait)
                if len(raw) < size:
                    raise line.Lost(f"our bridge gave {len(raw)} of {size} bytes")
                raw = raw[skip:]
                queues, tape = (int.from_bytes(raw[5 + 3 * i:7 + 3 * i], "big") for i in (3, 6))
                if queues >> 1 & 1:
                    raise Torn("our tape was full")
                head += (tape & 511) - head & 511
                words += self.kept(last, head)
                got = [int.from_bytes(raw[i + 1:i + 3], "big") if raw[i] & 1 else None for i in range(28, 28 + 3 * n, 3)]
                if None in got:
                    raise line.Lost("our chip gave no word of its tape")
                last, ended = (start, got), ended or over
                if look and len(words) >= LOOK:
                    look = False
                    if shortest(words) >= SLOW:
                        raise Slow
            words += self.kept(last, head)
            if look and shortest(words) >= SLOW:
                raise Slow
            if pairs and any(w & 0xFFF == 0xFFF for w in words[1:]):
                raise Torn("our host marked time too late")
        except (Torn, Slow):
            left = sum(size for *_, size, _ in flight)
            if len(port.read(left, port.wait)) < left:
                raise line.Lost("our bridge gave too few bytes") from None
            raise
        return words

    @staticmethod
    def kept(last, head):
        """words of a last read, if none of these can have been written over before"""
        if last and last[1] and head - last[0] > FULL:
            raise Torn("newer words came before our host read these")
        return last[1] if last else []

    # ---- our chip speaks ----
    def examine(self, judge, talk, learned, role, program=None):
        """why our chip fails on one side of a language, nothing if all is right"""
        known = {k: talk[k] for k in ("text", "name", "scale")}
        return self.runs(judge, judge.ask("examine", learned=learned, role=role, program=program, **known))["why"]

    def runs(self, judge, q):
        """plays what our judge asks for, one run after another, until it says why our chip fails or that all is right"""
        b = self.b
        if "why" in q:
            return q
        b.reset()
        for i, source in enumerate(q["hear"]):
            b.hear(f"uio{i}", source)
        b.hear("ui0", q["mark"])
        b.play((2 << 4 | q["idle"]).to_bytes(3, "big"))         # so no wire moves as a run begins
        self.code(q["code"])
        data, poly = [], q["poly"]
        for at, word in q["data"]:
            if data and data[-1][0] + len(data[-1][1]) == at:
                data[-1][1].append(word)
            else:
                data.append((at, [word]))
        while "why" not in q:
            seen, words = self.once(q, data, poly)
            q = judge.ask("next", seen=seen, words=words)
        return q

    def once(self, q, data, poly):
        """one run, gives what our recorder heard and words for a host

        all commands which have to come on exact clocks wait in our bridge behind some which only take time, so each run is as a last"""
        b, port, wait = self.b, self.port, (b"V", 12)
        b.reset()
        for at, words in data:
            b.write(at, words)
        self.load(bytes.fromhex(q["play"]))
        start, go = framed(0x60, 0, 0), (b"G", 1)
        some = [(b"X", 1), wait, framed(0xA0, 0, 0, *halves([poly, 0])), (b"A", 1)]
        some += [wait, go, start] if q["free"] else [start, wait, go]
        if q["gives"]:
            some.append(framed(0x40, *halves(q["gives"])))
        lasts, words = q["clocks"] / (b.khz * 1000), []
        self.asked(some)
        over = port.now() + lasts
        if not q["dry"] and q["count"] > QUEUE:         # our chip waits while this queue is full, so our host takes words at once
            words = b.drain(1, q["count"], lasts + 4 * port.gap)
        port.sleep(max(0, over - port.now()))
        seen = [(t, v & 0x1FF) for t, v in b.recorded()]
        if not q["dry"]:
            words += b.drain(1, q["count"] - len(words), 4 * port.gap) + b.pull(1, 1)
        return seen[:1] + [now for was, now in zip(seen, seen[1:]) if was[1] != now[1]], words


# ---- a whole draw ----
Row = collections.namedtuple("Row", "number verdict controller device control exchanges changes words digest seconds why")


class Play:
    """one language after another, while learners work on those our chip has heard"""

    def __init__(self, r, root, env, ear):
        self.r, self.log, self.seed = r, r.log, r.draw or os.environ.get("WORDS") or SEED
        self.root, self.env = root, env
        self.strangers, self.judge = Truth(root, env), Truth(root, env)
        self.ears = Ears(r.b, r.log, ear)
        self.numbers = self.chosen(r.numbers)
        self.rows, self.controls = [], collections.Counter()

    def close(self):
        self.strangers.close()
        self.judge.close()

    def chosen(self, words):
        """numbers such as 3,17 or 600-999, or a part such as 1/4 of all"""
        if words and "/" not in words:
            ends = [[int(n) for n in some.split("-")] for some in words.split(",")]
            return [n for some in ends for n in range(some[0], some[-1] + 1)]
        part, parts = map(int, (words or "1/1").split("/"))
        return list(range(DRAWN if self.r.real else int(os.environ.get("MANY", 8))))[part - 1::parts]

    def play(self, over):
        """goes through all numbers until over() says time is up"""
        left, ahead, waiting = collections.deque(self.numbers), collections.deque(), collections.deque()
        try:
            while left or ahead or waiting:
                if over():
                    left.clear()
                while left and len(ahead) < 2:
                    ahead.append(left.popleft())
                    self.strangers.post("talk", seed=self.seed, n=ahead[-1], host=HOST)
                if ahead and len(waiting) < LEARNERS and not (waiting and waiting[0][2].over()):
                    n = ahead.popleft()
                    try:
                        talk = self.strangers.take()
                        words = self.ears.safe(lambda: self.ears.hear(talk["reels"]))
                    except Broken as e:
                        self.keep(Row(n, "broken", "", "", "", 0, 0, 0, "", 0, str(e)), None)
                        continue
                    waiting.append((talk, words, Learner(self.root, self.env, words)))
                    continue
                talk, words, learner = waiting.popleft()
                self.keep(*self.judged(talk, words, learner))
        finally:
            for *_, learner in waiting:
                learner.close()

    def judged(self, talk, words, learner):
        """a row for one language, and what our learner wrote"""
        n, sides, control, learned, broken, begin = talk["n"], {}, "", None, "", learner.start
        try:
            learned, why = learner.said()
            for role in ROLES if learned else ():
                if role not in talk["stopped"]:
                    sides[role] = self.ears.safe(lambda: self.ears.examine(self.judge, talk, learned, role))
            if learned and len(sides) == 2 and not any(sides.values()):
                control = self.control(talk, learned)
        except Broken as e:
            broken, why = str(e), ""
        bad = sum(map(bool, sides.values()))
        verdict = "broken" if broken else "gave up" if not learned else "stopped" if talk["stopped"] else ORDER[(0, 1, 3)[bad]]
        said = [broken or why, *(f"{role}, {why}" for role, why in sides.items() if why), *(f"{k} stopped, {v}" for k, v in talk["stopped"].items())]
        told = {role: "" if role not in sides else "wrong" if sides[role] else "right" for role in ROLES}
        digest = hashlib.sha256("\n".join(words).encode()).hexdigest()[:16]
        return Row(n, verdict, told["controller"], told["device"], control, talk["exchanges"], sum(r["changes"] for r in talk["reels"]),
                   sum(len(row.split()) for row in words), digest,
                   round(time.monotonic() - begin, 1), "; ".join(t for t in said if t)), (talk, words, learned)

    def control(self, talk, learned):
        """one side of a changed copy of these lines, which has to fail"""
        n, copies = talk["n"], self.judge.ask("controls", name=talk["name"], learned=learned)
        kinds = [k for k in sorted(copies, reverse=bool(n >> 1 & 1)) if copies[k]]
        if not kinds:
            return ""
        why = self.ears.safe(lambda: self.ears.examine(self.judge, talk, learned, ROLES[n & 1], copies[kinds[0]]))
        self.controls[kinds[0], bool(why)] += 1
        self.log(n, "control,", kinds[0], "for our", ROLES[n & 1], "noticed," if why else "NOT NOTICED,", why)
        return "noticed" if why else "missed"

    def keep(self, row, more):
        self.rows.append(row)
        self.log(*(f"{k} {v}" for k, v in row._asdict().items() if v != ""))
        if not more:
            return
        talk, words, learned = more
        if learned:
            self.log("learned lines", repr(learned))
        if row.verdict not in ("learned", "stopped"):
            self.log("true lines", repr(talk["text"]))
            self.log("words", base64.b64encode(zlib.compress("\n".join(words).encode(), 9)).decode())

    # ---- what came out ----
    def count(self, verdict):
        return sum(row.verdict == verdict for row in self.rows)

    def missed(self):
        return sum(n for (_, seen), n in self.controls.items() if not seen)

    def said(self):
        parts = [f"{self.count('learned')} of {len(self.rows)} languages learned and spoken on both sides"]
        parts += [f"{self.count(v)} {v}" for v in ORDER[1:] if self.count(v)]
        parts += [f"{n} not reached" for n in [len(self.numbers) - len(self.rows)] if n]
        played = sum(self.controls.values())
        return ", ".join([*parts, f"{played - self.missed()} of {played} changed copies noticed",
                          f"{sum(row.exchanges for row in self.rows):,} exchanges and {sum(row.changes for row in self.rows):,} level changes heard",
                          f"{sum(row.words for row in self.rows):,} words read"])

    def table(self):
        """a line for each language which was not learned"""
        return [f"{row.number:4} {row.verdict:9} {row.why[:150]}" for row in sorted(self.rows) if row.verdict != "learned"]


def compared(rows, text):
    """how many verdicts are as in a simulation of a same draw, whose rows have a number and a verdict in front"""
    was = {int(m[1]): m[2] for m in re.finditer(r"(?m)^(\d+),(\w[\w ]*)", text)}
    both = [row for row in rows if row.number in was]
    return sum(was[row.number] == row.verdict for row in both), len(both)


def program(asset):
    """both programs which listen, learn/ear.s comes first"""
    return asm.assemble("".join(f".program {name}\n{asset(path).decode()}\n" for name, path in (("ear", "learn/ear.s"), ("window", "window.s"))))
