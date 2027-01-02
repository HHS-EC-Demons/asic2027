#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells which protocols of spots.txt show a fault of faults.RARE, spot.py part parts plays, then numbers of faults if not all"""

import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
import faults                       # noqa: E402
import run                          # noqa: E402

PART, PARTS, PLAYS, *SOME = map(int, sys.argv[1:])


def write(maker, text, role):
    try:
        return maker.write(text, role)
    except maker.Limit:
        return None


def plays(what):
    seed, i, text, role, (_, prog, poly) = what
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        for n in range(PLAYS):
            f.write("\n".join([f"task {n} {i + 1 + 100003 * n}", "sheet 0", text.rstrip(), ".", f"program {run.ROLES.index(role)}"]
                              + [" ".join(f"{x:x}" for x in g) for g in run.frames(prog, poly)] + ["."]) + "\n")
        f.flush()
        got = subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True, env={**os.environ, **run.HARD})
    why = [json.loads(line)[role] for line in got.stdout.splitlines()]
    return seed[:8], i, role, sum(map(bool, why)), next(filter(None, why), "")


rows = [(seed, int(i)) for seed, _, ids in (line.strip().partition(":=") for line in open(os.path.join(HERE, "spots.txt"))) for i in ids.split(",")]
todo = [(seed, i, draw.text(draw.draw(seed, i))) for seed, i in rows[PART - 1::PARTS]]
right = {(seed, i, role): write(describe, text, role) for seed, i, text in todo for role in run.ROLES}
for what, file, *changes in [faults.RARE[k] for k in SOME] or faults.RARE[1:]:
    maker, jobs = faults.compiler(file, *changes), []
    for seed, i, text in todo:
        for role in run.ROLES:
            new, old = write(maker, text, role), right[seed, i, role]
            if new and (not old or new[0] != old[0]):
                jobs.append((seed, i, text, role, new))
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for seed, i, role, n, why in pool.map(plays, jobs):
            print("spot", what, "|", seed, i, role, n, "of", PLAYS, why, flush=True)
