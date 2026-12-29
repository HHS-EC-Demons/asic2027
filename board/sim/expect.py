#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays each case of our larger blind test through our bridge into our chip in simulation, for answers a board has to give

usage expect.py part parts out.csv
      expect.py table lottery.csv parts of all tasks
"""

import collections
import csv
import multiprocessing
import os
import random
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
LATE = {"real": 2, "none": 3, "early": 0}       # clocks a rise and a fall need through both real pads, as in fast.cpp


class Port:
    """a serial line which takes no time, with methods of line.Port"""

    gap, wait, long = 0.0003, 1, 0.05

    def __init__(self, exe):
        self.sim = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.out, self.late = b"", LATE["real"]

    def write(self, data):
        self.out += data

    def read(self, n, _, words=0, stop=0):
        self.sim.stdin.write(struct.pack("<5I", len(self.out), n, words, stop, self.late) + self.out)
        self.sim.stdin.flush()
        self.out = b""
        size, self.went = struct.unpack("<2I", self.sim.stdout.read(8))
        got = self.sim.stdout.read(size)
        self.at = struct.unpack(f"<{size}I", self.sim.stdout.read(4 * size))
        return got


class Board:
    """our chip with nine.s, on our bridge"""

    def __init__(self):
        self.port = Port(os.path.join(HERE, "..", "build", "fast", "fast"))
        self.b = line.Bench(self.port)
        self.b.board, self.b.khz, self.b.baud = 3, 60000, 1000000
        run = checks.Run(self.b, None, None, random.Random(1), print)
        prog = run.build("nine")
        run.load(prog)
        self.begin = lottery.starts(prog)

    def play(self, case, late="real", back=1, stop=0):
        """words of a case with a place for each, fewer if it ends soon after a name"""
        self.port.late = LATE[late]
        self.port.write(lottery.command(case, (0, 1, 30, 31), self.begin, back))
        first = 11 + 4 * back + 4 + len(self.begin) - 9 + 1
        got = self.port.read(first + 3 * lottery.words_of(case), 0, first, stop)
        parts = lottery.split(got, case, self.begin, back)
        assert stop or parts, case.row
        told = got[first:]
        words = [(i // 3, told[i + 1] << 8 | told[i + 2]) for i in range(0, len(told) - 2, 3) if told[i] & 1]
        at = [self.port.at[first + 3 * i + 2] - self.port.went for i, _ in words]
        assert at == [lottery.PULL + i * lottery.SLOT for i, _ in words], (at[:3], words[:3])
        return words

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
        got = {late: lottery.answer(case, board.play(case, late, 1 + i)) for i, late in enumerate(LATE)}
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
    elif sys.argv[1] == "table":
        table(sys.argv[2], sys.argv[3:])
    else:
        play(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
