#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""how many of 200 random one symbol changes of our rtl some test or proof catches

python3 bench/faults.py alike 0/8            # proves which changes make no difference
python3 bench/faults.py quick 0/8 FILE...    # quick tests on all others
python3 bench/faults.py proof 0/1 FILE...    # proofs on what quick tests missed
python3 bench/faults.py after 0/1 FILE...    # proves which of these make no difference after a reset
python3 bench/faults.py slow 0/6 FILE...     # slow tests on what is left
python3 bench/faults.py count 0/1 FILE...
python3 bench/faults.py list 0/1 FILE...     # how each one ended, as docs/faults.csv holds
"""

import collections
import csv
import os
import pathlib
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

CAUGHT = "test", "mutant", "proof"
OUT = "alike", "no build"           # these are no faults
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "test"), str(ROOT / "formal")]

import mutants  # noqa: E402

os.environ["PWD"] = str(ROOT / "test")          # our Makefile finds files by it
DRAWN = random.Random(2027).sample(mutants.every()[1:], 200)


def tests(names, todo):
    mutants.TESTS[:] = names
    mutants.LIMIT.update(dict.fromkeys(names, 7200))        # our longest test needs over half an hour on a slow runner
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        if not all(list(pool.map(mutants.healthy, names))):
            sys.exit("a test fails on rtl as it is, so fix that first")
        for row in pool.map(mutants.hunt, todo):
            print(row, flush=True)


def main():
    stage, part, *files = sys.argv[1:]
    k, n = map(int, part.split("/"))
    how = mutants.ends(files)
    end = {s: how.get((f"{s[0]}.v:{s[1]}", s[2]), "") for s in DRAWN}
    left = [s for s in DRAWN if not end[s].startswith(CAUGHT + OUT)][k::n]
    if stage == "alike":
        import alike
        with ProcessPoolExecutor(os.cpu_count(), initializer=alike.start) as pool:
            for row in pool.map(alike.look, DRAWN[k::n]):
                print(row, flush=True)
    elif stage == "quick":
        tests(list(mutants.TESTS), [s for s in DRAWN if not end[s].startswith("alike")][k::n])
    elif stage == "proof":
        import breaks
        proved = re.findall(r"^\.\./src/(\w+)\.v$", (ROOT / "formal" / "core.sby").read_text(), re.M)
        if "\tmissed\t" not in breaks.look(mutants.every()[0]):
            sys.exit("a proof fails on rtl as it is, so fix that first")
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for row in pool.map(breaks.look, [s for s in left if s[0] in proved]):
                print(row, flush=True)
    elif stage == "after":
        import after
        with ProcessPoolExecutor(os.cpu_count()) as pool:
            for row in pool.map(after.look, left):
                print(row, flush=True)
    elif stage == "slow":
        tests(mutants.SLOWER, left)
    elif stage == "list":
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(["place", "change", "end"])
        w.writerows([f"{s[0]}.v:{s[1]}", s[2], e if e.startswith(CAUGHT + OUT) else f"missed, {e}"] for s, e in end.items())
    else:
        ends = collections.Counter("caught" if e.startswith(CAUGHT) else e if e.startswith(OUT) else "missed"
                                   for e in end.values())
        print(dict(ends))
        for s, e in end.items():
            if not e.startswith(CAUGHT + OUT):
                print(f"{s[0]}.v:{s[1]}", s[2], e or "never ran", sep="\t")


if __name__ == "__main__":
    main()
