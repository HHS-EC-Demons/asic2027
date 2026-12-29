#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays each case of our larger blind test through our bridge into our chip in simulation, for answers a board has to give

usage expect.py out.csv part parts
"""

import collections
import csv
import multiprocessing
import os
import random
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import checks  # noqa: E402
import line  # noqa: E402
import lottery  # noqa: E402

CASES = os.path.join(HERE, "..", "..", "docs", "signals", "blind_lottery.csv")
BACK = 1
REAL, NONE, EARLY = 2, 3, 0         # clocks for a rise and a fall through both real pads, as in fast.cpp


class Port:
    """a serial line which takes no time, with methods of line.Port"""

    gap, wait, long = 0.0003, 1, 0.05

    def __init__(self, exe):
        self.sim = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.out, self.clocks, self.late = b"", 0, REAL

    def write(self, data):
        self.out += data

    def read(self, n, _, words=0, stop=0):
        self.sim.stdin.write(struct.pack("<5I", len(self.out), n, words, stop, self.late) + self.out)
        self.sim.stdin.flush()
        self.out = b""
        size, self.went = struct.unpack("<2I", self.sim.stdout.read(8))
        got = self.sim.stdout.read(size)
        self.at = struct.unpack(f"<{size}I", self.sim.stdout.read(4 * size))
        self.clocks += self.at[-1] if size else 0
        return got


class Board:
    """our chip with nine.s, on our bridge"""

    def __init__(self):
        self.port = Port(os.path.join(HERE, "..", "build", "fast", "fast"))
        bench = line.Bench(self.port)
        bench.board, bench.khz, bench.baud = 3, 60000, 1000000
        run = checks.Run(bench, None, None, random.Random(1), print)
        prog = run.build("nine")
        run.load(prog)
        self.begin = lottery.starts(prog)

    def play(self, case, late=REAL, stop=0, back=BACK):
        """words of a case with a place for each, fewer if it ends soon after a name"""
        self.port.late = late
        data = lottery.command(case, (0, 1, 30, 31), self.begin, back)
        first = 11 + 4 * back + 4 + len(self.begin) - 9 + 1
        want = first + 3 * lottery.words_of(case)
        self.port.write(data)
        got = self.port.read(want, 0, first, stop)
        if not stop:
            assert lottery.split(got, case, self.begin, back), case.row
        told, at = got[first:], self.port.at[first:]
        words = [(i // 3, told[i + 1] << 8 | told[i + 2]) for i in range(0, len(told) - 2, 3) if told[i] & 1]
        clocks = [at[3 * i + 2] - self.port.went for i, _ in words]
        assert clocks == [lottery.PULL + i * lottery.SLOT for i, _ in words] or os.environ.get("LOOK"), clocks[:3]
        return words


def look(n):
    """some cases with all their clocks, to set those of lottery.py"""
    board, rnd = Board(), random.Random(5)
    for some in lottery.turns(lottery.rows(open(CASES).read()), rnd)[0][:n]:
        case = lottery.made([row | {"ms": ""} for row in some[:1]])[0]
        began = time.time()
        words = board.play(case)
        p = board.port
        first = 11 + 4 * BACK + 4 + len(board.begin) - 9 + 1
        print(case.row["kind"], case.row["seed"], len(case.entries) // 3, "entries", case.clocks, "clocks, player began at", p.went,
              "answers to frames at", [t - p.went for t in p.at[first - 24:first]], "words at", [t - p.went for t in p.at[first + 2:first + 14:3]],
              "last", p.at[-1] - p.went, f"{p.at[-1] / (time.time() - began) / 1e6:.3f} MHz", [f"{w:x}" for _, w in words[:6]], words[:2],
              lottery.answer(case, words), {k: case.row[k] for k in ("verdict", "ms", "answer")}, flush=True)


if __name__ == "__main__":
    look(int(sys.argv[2]))
