#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""compares our compiler with an older one on protocols which both get

usage before.py results.json folder, where results.json comes from run.py and a folder holds tools of an older commit
a program which both write did equally well for both, and any other older program is played here
"""

import collections
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import run                          # noqa: E402

NEW = run.describe
NAMES = "describe", "lines", "sheet", "asm"


def older(folder):
    """each of our processes needs our compiler as it was"""
    global OLD
    keep = {name: sys.modules.pop(name) for name in NAMES}
    sys.path.insert(0, folder)
    import describe
    sys.path.pop(0)
    sys.modules.update(keep)
    OLD = describe


def program(describe, text, role):
    try:
        return describe.write(text, role)[0]
    except describe.Limit:
        return None


def before(r):
    """how a protocol did with our older compiler"""
    old = {role: program(OLD, r["text"], role) for role in run.ROLES}
    other = [role for role in run.ROLES if old[role] and old[role] != program(NEW, r["text"], role)]
    wrong = any(old[role] and run.outcome(r, role) != "works" for role in run.ROLES if role not in other)
    if other:
        run.describe, run.Limit = OLD, OLD.Limit
        played = run.bench(r["id"], r["text"], {})
        run.describe, run.Limit = NEW, NEW.Limit
        wrong |= any(run.outcome(played, role) != "works" for role in other)
    return "wrong" if wrong else "works" if all(old.values()) else "stopped"


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        rows = [json.loads(line) for line in f]
    with ProcessPoolExecutor(initializer=older, initargs=(sys.argv[2],)) as pool:
        olds = list(pool.map(before, rows, chunksize=16))
    count = collections.Counter((r["seed"], old, run.verdict(r)) for r, old in zip(rows, olds))
    print("| seed | older | newer | protocols |\n|---|---|---|---|")
    for (seed, old, new), n in sorted(count.items()):
        print(f"| {seed[:12]} | {old} | {new} | {n} |")
    for r, old in zip(rows, olds):
        new = run.verdict(r)
        if (old, new) in (("works", "stopped"), ("works", "wrong"), ("stopped", "wrong")):
            print(f"worse, {r['seed'][:12]} {r['id']} {old} before and {new} now")
        if old == "wrong":
            print(f"{r['seed'][:12]} {r['id']} was wrong before and {new} now")
