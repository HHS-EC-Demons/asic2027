#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays protocols many times beside a rival host, trial.py part parts plays clocks seed:count[:fast][:tight][:device] ...

count is how many, or numbers as =12,45"""

import collections
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
import run                          # noqa: E402

PART, PARTS, PLAYS, TURNS = map(int, sys.argv[1:5])


def job(what):
    seed, i, fast, only_tight, device = what
    p = draw.draw(seed, i)
    if fast and p["rate"] < 400000:
        return None
    text, out, kind = draw.text(p), [], {}
    for k, role in enumerate(run.ROLES):
        if device and role != "device":
            kind[role] = "stopped"
            continue
        for tries in (0,), describe.TRIES:
            try:
                _, prog, poly = describe.write(text, role, tries)
            except describe.Limit:
                kind[role] = "stopped"
                continue
            kind[role] = "tight" if len(tries) > 1 else "simple"
            out += [f"program {k}"] + [" ".join(f"{x:x}" for x in f) for f in run.frames(prog, poly)] + ["."]
            break
    if only_tight and "tight" not in kind.values() or not out:
        return None
    wrong, met = collections.Counter(), 0
    for worst in False, True:
        env = {**os.environ, "TURNS": str(TURNS), "PORT": str(TURNS // 9)}
        if worst:
            env["WORST"] = env["BUSY"] = "1"
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
            for n in range(PLAYS):
                f.write("\n".join([f"task {n} {i + 1 + 100003 * n}", "sheet 0", text.rstrip(), ".", *out]) + "\n")
            f.flush()
            got = subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True, env=env)
        rows = [json.loads(line) for line in got.stdout.splitlines()] if not got.returncode else []
        met += sum(r["turns"] for r in rows)
        for role in run.ROLES:
            if kind[role] != "stopped":
                for r in rows or [{}]:
                    why = r.get(role, f"bench ended with {got.returncode}")
                    if why:
                        wrong[role, "worst" if worst else "any", why] += 1
    return seed, i, kind, wrong, text, met


if __name__ == "__main__":
    todo = []
    for word in sys.argv[5:]:
        seed, count, *flags = word.split(":")
        ids = map(int, count[1:].split(",")) if count[0] == "=" else range(int(count))
        todo += [(seed, i, "fast" in flags, "tight" in flags, "device" in flags) for i in ids]
    count, turns = collections.Counter(), 0
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for got in pool.map(job, todo[PART - 1::PARTS], chunksize=4):
            if not got:
                continue
            seed, i, kind, wrong, text, met = got
            turns += met
            for role in run.ROLES:
                bad = sum(n for (r, *_), n in wrong.items() if r == role)
                count[seed[:8], role, kind[role], "wrong" if bad else "right" if kind[role] != "stopped" else "stopped"] += 1
                if bad:
                    said = [x for x in text.splitlines() if x.startswith(("code", "rate"))]
                    print("wrong", seed[:8], i, role, kind[role], bad, "of", 2 * PLAYS, *said,
                          [(w, why[:90], n) for (r, w, why), n in wrong.most_common(4) if r == role], flush=True)
    for key, n in sorted(count.items()):
        print("sum", *key, n)
    print("sum turns", turns)
