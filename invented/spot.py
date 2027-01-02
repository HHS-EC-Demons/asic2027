#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells which protocols show a fault of faults.py, played as there

spot.py part parts plays 2,5,f6 [seed:first:last ...], numbers in RARE or behind an f in FAULTS, and protocols of spots.txt if nobody names a seed"""

import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
import faults                       # noqa: E402
import run                          # noqa: E402

PART, PARTS, PLAYS = map(int, sys.argv[1:4])
SOME = sys.argv[4].split(",")


def row(k):
    """environment of its plays, name, file and changes of a fault"""
    return ({"WORST": "1"}, *faults.FAULTS[int(k[1:])]) if k[0] == "f" else (run.HARD, *faults.RARE[int(k)][1:])


@lru_cache(None)
def maker(k):
    return faults.compiler(*row(k)[2:])


def write(maker, text, role):
    try:
        return maker.write(text, role)
    except maker.Limit:
        return None


def changed(what):
    """programs of this protocol which a fault changes"""
    seed, i = what
    p = draw.draw(seed, i)
    if p["rate"] < 400000:
        return []
    text, out = draw.text(p), []
    for role in run.ROLES:
        old = write(describe, text, role)
        for k in SOME:
            new = write(maker(k), text, role)
            if new and (not old or new[0] != old[0]):
                out.append((k, seed, i, text, role, new))
    return out


def plays(what):
    k, seed, i, text, role, (_, prog, poly) = what
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        for n in [i, *range(PLAYS - 1)]:
            f.write("\n".join([f"task {n} {n + 1}", "sheet 0", text.rstrip(), ".", f"program {run.ROLES.index(role)}"]
                              + [" ".join(f"{x:x}" for x in g) for g in run.frames(prog, poly)] + ["."]) + "\n")
        f.flush()
        got = subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True, env={**os.environ, **row(k)[0]})
    why = [json.loads(line)[role] for line in got.stdout.splitlines()]
    return k, seed[:8], i, role, sum(map(bool, why)), next(filter(None, why), "")


if __name__ == "__main__":
    if sys.argv[5:]:
        rows = [(seed, i) for seed, first, last in (word.split(":") for word in sys.argv[5:]) for i in range(int(first), int(last))]
    else:
        with open(os.path.join(HERE, "spots.txt")) as f:
            rows = [(seed, int(i)) for seed, _, ids in (line.strip().partition(":=") for line in f) for i in ids.split(",")]
    with ProcessPoolExecutor() as pool:
        jobs = sorted((job for some in pool.map(changed, rows[PART - 1::PARTS], chunksize=16) for job in some), key=lambda job: job[0])
    print(len(jobs), "programs change", flush=True)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for k, seed, i, role, n, why in pool.map(plays, jobs):
            print("spot", row(k)[1], "|", seed, i, role, n, "of", PLAYS, why, flush=True)
