#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays each case of our larger blind test through our bridge into our chip in simulation, for answers a board has to give

usage expect.py part parts out.csv
      expect.py table lottery.csv parts of all tasks
      expect.py check part parts, and with chance behind these each edge needs no clock or one through both real pads by chance
      expect.py again bench.log, plays levels which a board heard for each device whose answer differed, and compares words
"""

import collections
import csv
import multiprocessing
import os
import random
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import checks  # noqa: E402
import line  # noqa: E402
import lottery  # noqa: E402

CASES = os.path.join(HERE, "..", "..", "docs", "signals", "blind_lottery.csv")
KEY = ["kind", "seed", "start", "free"]


class Port:
    """a serial line which takes no time, with methods of line.Port"""

    gap, wait, long = 0.0003, 1, 0.05

    def __init__(self, exe):
        self.sim = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.out, self.late, self.own, self.clocks = b"", 2, [], 0

    def write(self, data):
        self.out += data

    def read(self, n, _, words=0, stop=0):
        self.sim.stdin.write(struct.pack("<6I", len(self.out), n, words, stop, self.late, len(self.own)) + self.out
                             + b"".join(struct.pack("<2I", *change) for change in self.own))
        self.sim.stdin.flush()
        self.out, self.own = b"", []
        size, self.went = struct.unpack("<2I", self.sim.stdout.read(8))
        got = self.sim.stdout.read(size)
        self.at = struct.unpack(f"<{size}I", self.sim.stdout.read(4 * size))
        self.clocks += self.at[-1] if size else 0
        return got

    def now(self):
        """seconds on a clock of our chip, which no byte to our bridge takes"""
        return self.clocks / 60e6


class Board:
    """our chip with nine.s, on our bridge"""

    def __init__(self, log=print):
        self.port = Port(os.path.join(HERE, "..", "build", "fast", "fast"))
        self.b = line.Bench(self.port)
        self.b.board, self.b.khz, self.b.baud = 3, 60000, 1000000
        self.run = checks.Run(self.b, None, None, random.Random(1), log)
        prog = self.run.build("nine")
        self.run.load(prog)
        self.begin = lottery.starts(prog)

    def play(self, case, late="real", back=1, stop=0, own=False):
        """words of a case with a place for each, fewer if it ends soon after a name"""
        rise, fall = lottery.PADS[late]
        self.port.late = rise | fall << 1
        self.port.write(lottery.command(case, [40 + wire for wire in case.order] if own else (0, 1, 30, 31), self.begin, back))
        _, first, end = lottery.places(case, self.begin, back)
        got = self.port.read(end, 0, first, stop)
        assert stop or lottery.split(got, case, self.begin, back), case.row
        told = got[first:]
        words = [(i // 3, told[i + 1] << 8 | told[i + 2]) for i in range(0, len(told) - 2, 3) if told[i] & 1]
        at = [self.port.at[first + 3 * i + 2] - self.port.went for i, _ in words]
        assert at == [lottery.PULL + i * lottery.SLOT for i, _ in words], (at[:3], words[:3])
        return words

    def recorded(self):
        """all changes our recorder has, as bytes"""
        n = int.from_bytes(self.b.ask(b"N", 2), "big")
        return self.b.ask(b"D" + n.to_bytes(2, "big"), 4 * n + 1)[:-1]

    def spoil(self, r):
        """random words on a tape and where our chip keeps words of its threads"""
        self.b.write(256, [r.getrandbits(16) for _ in range(224)])
        self.b.write(512, [r.getrandbits(16) for _ in range(512)])


def one(some):
    """rows of one wave, first played until a name comes, then exactly as on a board, with each delay of its pads"""
    whole = lottery.made([row | {"ms": ""} for row in some])
    some = [row | {"ms": lottery.answer(case, board.play(case, stop=2 * lottery.SLOT))["ms"]} for row, case in zip(some, whole)]
    out = []
    for row, case in zip(some, lottery.made(some)):
        got = {late: lottery.answer(case, board.play(case, late, 1 + i)) for i, late in enumerate(lottery.PADS)}
        board.spoil(random.Random(f"{row}"))
        spoilt = lottery.answer(case, board.play(case, back=9))
        assert got["real"]["ms"] == row["ms"], (row, got)
        out.append({k: row[k] for k in KEY} | got["real"] | {
            "entries": len(case.entries) // 3, "clocks": case.clocks, "spoilt": int(spoilt != got["real"]),
            **{f"{late} {k}": got[late][k] for late in ("none", "early") for k in ("ms", "answer", "words", "told")}})
    return out


def start():
    global board
    board = Board()


def play(part, parts, out):
    waves = collections.defaultdict(list)
    for row in lottery.rows(open(CASES).read()):
        waves[row["kind"], row["seed"]].append(row)
    waves = random.Random(1).sample(list(waves.values()), len(waves))[part - 1::parts]
    with multiprocessing.Pool(os.cpu_count(), start) as pool, open(out, "w", newline="") as f:
        for i, rows in enumerate(pool.imap(one, waves)):
            if not i:
                file = csv.DictWriter(f, rows[0], lineterminator="\n")
                file.writeheader()
            file.writerows(rows)
            f.flush()
            if i % 20 == 0:
                print(i, "of", len(waves), "waves", rows[0], flush=True)


def table(out, files):
    """our file for a board, and tables of what changed against our first result"""
    rows = {tuple(r[k] for k in KEY): r for f in files for r in lottery.rows(open(f).read())}
    old = {tuple(r[k] for k in KEY): r for r in lottery.rows(open(CASES).read())}
    assert len(rows) == len(old) == 8640 and rows.keys() == old.keys(), len(rows)
    rows = {key: rows[key] for key in old}
    kinds = list(dict.fromkeys(key[0] for key in old))
    names = {"undecided": "no name"}
    print("kind, cases, right, no name, wrong, of no name cut at 4096 entries, before right, no name, wrong")
    for kind in (*kinds, None):
        mine = [key for key in old if kind in (None, key[0])]
        now = collections.Counter(rows[k]["verdict"] for k in mine)
        was = collections.Counter(names.get(old[k]["verdict"], old[k]["verdict"]) for k in mine)
        cut = sum(rows[k]["verdict"] == "no name" and rows[k]["entries"] == "4096" for k in mine)
        print(kind or "all", len(mine), *(now[v] for v in ("right", "no name", "wrong")), cut, *(was[v] for v in ("right", "no name", "wrong")))
    print("\ncases with another verdict or name than before")
    why = collections.Counter()
    for k, r in rows.items():
        o = old[k]
        if r["answer"] == o["answer"]:
            continue
        late = bool(o["ms"]) and float(o["ms"]) * 60000 > int(r["clocks"]) - lottery.FIRST
        cause = "before a name came at 4096 entries" if not r["answer"] and late else "other"
        why[k[0], cause] += 1
        if cause == "other":
            print("other", *k, "now", r["verdict"], r["ms"], r["answer"], r["entries"], r["clocks"], "before", o["verdict"], o["ms"], o["answer"])
    print(dict(why))
    apart = sorted(float(r["ms"]) - float(old[k]["ms"]) for k, r in rows.items() if r["answer"] and r["answer"] == old[k]["answer"])
    print("ms of a name against before", [round(apart[int(q * (len(apart) - 1))], 3) for q in (0, .01, .1, .5, .9, .99, 1)])
    print("\nkind, cases whose answer, words or time differ with no delay of pads, and with rise and fall both early")
    for kind in (*kinds, None):
        mine = [r for k, r in rows.items() if kind in (None, k[0])]
        print(kind or "all", *(sum(r[f"{late} {what}"] != r[what] for r in mine) for late in ("none", "early") for what in ("answer", "told", "ms")))
    for late in ("none", "early"):
        for k, r in rows.items():
            if r[f"{late} answer"] != r["answer"]:
                print(late, *k, "real", r["ms"], r["answer"], "against", r[f"{late} ms"], r[f"{late} answer"])
    print("spoilt memory changes", sum(r["spoilt"] != "0" for r in rows.values()), "cases")
    size = [24 + 3 * int(r["entries"]) + 41 + 3 * lottery.words_of(lottery.Case(0, 0, 0, 0, int(r["clocks"]), 0)) for r in rows.values()]
    print("bytes on a serial line", sum(size), "or", round(sum(size) / 6e6, 2), "minutes")
    with open(out, "w", newline="") as f:
        file = csv.DictWriter(f, [*KEY, "input", "verdict", "ms", "answer", "words", "told"], extrasaction="ignore", lineterminator="\n")
        file.writeheader()
        file.writerows(rows.values())


def check(share):
    """check lottery as on a real board, with every n-th turn of all devices"""
    lines, turns, late = [], lottery.turns, share[2]
    run = Board(lambda *words: lines.append(" ".join(map(str, words)))).run
    run.port.late = late
    run.real, run.minutes, lottery.turns = True, 1e9, lambda rows, rnd: turns(rows, rnd)[share[0]::share[1]]
    try:
        end = checks.hidden(run)
    except checks.Fail as e:
        end = f"failed, {e}"
    return end, lines


def whole(part, parts, chance):
    tasks, good = os.cpu_count(), True
    with multiprocessing.Pool(tasks) as pool:
        for end, lines in pool.imap(check, [(part - 1 + parts * i, parts * tasks, 4 if chance else 2) for i in range(tasks)]):
            print(end, *[t[:400] for t in lines if re.search("differ|lost|once|took|pads|changes", t)], sep="\n", flush=True)
            with open("check.log", "a") as f:
                f.write("\n".join(lines) + "\n")
            good &= not end.startswith("failed")
    return int(not good and not chance)


def edges(levels):
    """clocks and new levels of each wire"""
    out, was = [[] for _ in range(4)], 15
    for clock, level in levels:
        for wire, some in enumerate(out):
            if (level ^ was) >> wire & 1:
                some.append((clock, level >> wire & 1))
        was = level
    return out


def as_heard(case, heard, late):
    """levels as a board heard these and behind its last one as sent, and whether it heard all

    clocks of our player count from there on, and our recorder began so many clocks sooner
    """
    ours, theirs = edges(lottery.sent(case, *lottery.PADS["real"], 9999)), edges(heard)
    near = {(wire, v, t + late + d) for wire, one in enumerate(ours) for t, v in one for d in (-1, 0, 1)}
    assert 2 * sum((wire, v, t) in near for wire, two in enumerate(theirs) for t, v in two) > len(heard), "these are other levels"
    moves, every = collections.defaultdict(int), True
    for wire, (one, two) in enumerate(zip(ours, theirs)):
        more = len(two) - sum(t + late <= heard[-1][0] for t, _ in one)     # 2 for each pulse which nobody sent
        rest = one[len(two) - max(more, 0) // 2 * 2:]
        every &= not rest
        for clock, _ in [(t - late, v) for t, v in two] + rest:
            moves[clock] ^= 1 << wire
    out, level = [], 15
    for clock in sorted(moves):
        level ^= moves[clock]
        out.append((clock, level))
    return out, every


def own(case, levels, late=0):
    """words of our chip, and what it heard, if exactly these levels come in, so pads and wires of a board play no part"""
    board.port.own = [(t - late, v) for t, v in levels]
    return board.play(case, own=True), lottery.heard(board.recorded())


def again(path):
    """each answer of a board which differed, once our chip in simulation hears same levels on same clocks as this board"""
    start()
    rows = {tuple(r[k] for k in KEY): r for r in lottery.rows(checks.asset("lottery.csv").decode())}
    with open(path) as f:
        log = f.read()
    begin, name = r"^(?: *[\d.]+ \[lottery\] )?", r"(\w+) (\d+) (rest|mid traffic) (\w+)"
    found = {"first": re.findall(rf"{begin}{name} .* different \S+\n{begin}different, .* and words here ?(.*)(?:\n{begin}other levels (.*))?$",
                                 log, re.M),
             "second": re.findall(rf"{begin}once more {name} words (.*?) ?levels (.*)$", log, re.M)}
    # levels as sent must give what our player gives, and first plays of both show clocks between player, recorder and pins
    case = lottery.made([next(iter(rows.values()))])[0]
    levels, usual = lottery.sent(case, *lottery.PADS["real"], 9999), (board.play(case), lottery.heard(board.recorded()))
    recorder, late = usual[1][0][0] - levels[0][0], own(case, levels)[1][0][0] - usual[1][0][0]
    assert own(case, levels, late) == usual, late
    bad = 0
    for what, some in found.items():
        count = collections.Counter()
        for *key, words, heard in some:
            case = lottery.made([rows[tuple(key)]])[0]
            words = [(int(i), int(w, 16)) for i, w in (t.split(":") for t in words.split())]
            heard = [(int(t), int(v, 16)) for t, v in zip(*[iter(heard.split())] * 2)]
            levels, every = as_heard(case, heard, recorder) if heard else (lottery.sent(case, *lottery.PADS["real"], 9999), False)
            got, seen = own(case, levels, late)
            assert seen == [(t + recorder, v) for t, v in levels[:len(seen)]], key
            count["all", every] += 1
            count["equal", every] += got == words
            if got != words:
                bad += every
                print(what, *key, "still differs, with", "all levels of this board" if every else "its first levels", got)
        for every in (True, False):
            print(f"{what} plays, {count['equal', every]} of {count['all', every]} which differed have equal words in simulation with",
                  "all levels" if every else "first levels", "as this board heard them")
    return int(bad > 0)


def look(n):
    """some cases with a few of their clocks, to set those of lottery.py"""
    start()
    for some in lottery.turns(lottery.rows(open(CASES).read()), random.Random(5))[0][:n]:
        case = lottery.made([row | {"ms": ""} for row in some[:1]])[0]
        words = board.play(case, stop=1)
        print(case.row["kind"], case.row["seed"], case.clocks, words[:2], lottery.answer(case, words), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "look":
        look(int(sys.argv[2]))
    elif sys.argv[1] == "check":
        sys.exit(whole(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:] == ["chance"]))
    elif sys.argv[1] == "again":
        sys.exit(again(sys.argv[2]))
    elif sys.argv[1] == "table":
        table(sys.argv[2], sys.argv[3:])
    else:
        play(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
