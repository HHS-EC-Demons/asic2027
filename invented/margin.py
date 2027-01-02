#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""how close a level change may come to a sample on our Verilog, in clocks, for each way our compiler hears bits

each play has 96 random bits, and every level change stands as close to a sample as it may, before or after it
our chip stops between words, so it falls behind and hears from tape, at a speed of 1 to 8 clocks for each one
`margin.py all` prints a table, and `margin.py` ends with an error if distances of tools/lines.py go wrong once, or if one clock less never does
"""

import os
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import asm                          # noqa: E402
import lines                        # noqa: E402
import run                          # noqa: E402

WORDS, PLAYS = 6, 800 if sys.argv[1:] == ["all"] else 4000
EACH = {"timed": "p: get", "edge": "edge: ; p: get", "middle": "p: ; edge: get"}


def program(way, speed, p, q, waits):
    """hears six words of 16 bits, with so many rounds of a loop before each next one"""
    out = ["mark uio0", f"rewind {speed}", "mov h, bad", "wire in=tape0 ck=tape0", "mode tape", f"mov p, {p}", f"mov q, {q}"]
    if way != "edge":
        out.append("do 1 { edge: }")
    out.append("mode sync tape" if way == "timed" else "mode tape")
    for i, wait in enumerate(waits):
        if i:
            out += [f"mov z, {wait}", f"wait{i}:", f"dec z, wait{i}"]
        if way == "timed" and not i:
            out += ["do 1 { q: get }", "mov y, io", "do 15 { p: get }", "mov x, io", "shl y, 15", "or y, x"]
        else:
            out += [f"do 16 {{ {EACH[way]} }}", "mov y, io"]
        out.append("push 1, y")
    return "\n".join(out + ["halt", "bad:", "mov y, 0xbad", "push 1, y", "halt"]) + "\n"


def levels(way, rnd, p, q, before, after):
    """changes of a wire which starts high, and bits our chip should hear"""
    at, now, out, bits = 600 + rnd.randrange(16), 0, [], []
    out.append((at, now))
    if way == "timed":
        sample = at + q
        while len(bits) < 16 * WORDS:
            bits.append(now)
            if rnd.random() < 0.5 and len(bits) < 16 * WORDS:
                edge, now = rnd.choice((sample + after, sample + p - before)), 1 - now
                out.append((edge, now))
                sample = edge + q
            else:
                sample += p
    while len(bits) < 16 * WORDS:       # one change for each bit, and maybe one more just before a sample or a timer
        early = at + p - before
        if rnd.random() < 0.5:
            now = 1 - now
            out.append((early, now))
        bits.append(now)
        at, now = at + p + after, 1 - now
        out.append((at, now))
    return out, [int("".join(map(str, bits[i:i + 16])), 2) for i in range(0, 16 * WORDS, 16)]


def plays(way, speed, before, after, n):
    """tasks for our bench and words each should give"""
    for i in range(n):
        rnd = random.Random(f"{way} {speed} {before} {after} {i}")
        least = max(14, before + after + 2, after + 7)
        p = rnd.randrange(least, least + 16)
        q = rnd.randrange(max(6, before), p - after + 1) if way == "timed" else p
        waits = [rnd.randrange(1, 40) for _ in range(WORDS)]
        prog = asm.assemble(program(way, speed, p, q, waits))
        out, want = levels(way, rnd, p, q, before, after)
        yield ([" ".join(f"{x:x}" for x in f) for f in run.frames(prog)] + ["."] + [f"{at} 0 {level}" for at, level in out] + ["."]), want


def wrong(way, speed, before, after, n=PLAYS):
    """how many of n plays go wrong"""
    tasks = list(plays(way, speed, before, after, n))
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(line for task, _ in tasks for line in task) + "\n")
        f.flush()
        out = subprocess.run([os.path.join(HERE, "obj", "bench"), "raw", f.name], stdout=subprocess.PIPE, text=True, check=True).stdout
    got = [[int(x, 16) for x in line.split()] for line in out.splitlines()]
    assert len(got) == n
    return sum(g != want for g, (_, want) in zip(got, tasks))


def main():
    cases, bad = [], False
    for way in EACH:
        for speed, after in sorted(lines.AFTER.items()):
            far = 2 * speed + 4
            if sys.argv[1:] == ["all"]:
                cases += [(way, speed, before, far) for before in (1, 2, 3)]
                cases += [(way, speed, far, k) for k in range(1, 2 * speed + 2)]
            else:
                cases += [(way, speed, 1, after)] + [(way, speed, far, after - 1)] * (after > 1)
    print(f"way      speed  before  after  wrong of {PLAYS}")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for case, n in zip(cases, pool.map(lambda c: wrong(*c), cases)):
            fits = case[3] >= lines.AFTER[case[1]]
            bad |= fits == (n > 0)
            print("{:8} {:5} {:7} {:6}".format(*case), f"{n:6}", flush=True)
    sys.exit(bad and sys.argv[1:] != ["all"])


if __name__ == "__main__":
    main()
