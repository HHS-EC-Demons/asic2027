#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, writes a program for each role and plays both against bench.cpp

usage run.py play seed count [--part 1/8] [--out part.json]
      run.py table part*.json
seed is a word, or round and a number for a public random value of drand
"""

import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
from lines import Limit             # noqa: E402

ROLES = "controller", "device"
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"    # quicknet, a value each 3 seconds


def value(seed):
    """a seed in words, or what drand published in a round"""
    if not seed.startswith("round"):
        return seed
    url = f"https://api.drand.sh/{CHAIN}/public/{int(seed[5:])}"
    ask = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(ask, timeout=60) as r:
        got = json.load(r)
    print(json.dumps(got))
    return got["randomness"]


def frames(prog, poly):
    """what a host sends to load and start a program"""
    code = [h for w in prog.code for h in (w & 0xFFFF, w >> 16)]
    out = [[0x10, 0, *code]] + [[0x20, a, v] for a, v in prog.data.items()]
    return out + [[0xA0, 0, poly, 0], [0x60, 0]]


def task(seed, i):
    """text for bench.cpp, and what we know before it runs"""
    p = draw.draw(seed, i)
    text = draw.text(p)
    out = [f"task {i} {i + 1}", "sheet 0", text.rstrip(), "."]
    known = {"id": i, "text": text, "stopped": {}, "words": {}, "spoiled": {}}
    for k, role in enumerate(ROLES):
        q, way = draw.spoil(p, role, draw.Dice(f"{seed}/{i}/{role}"))
        known["spoiled"][role] = way
        try:
            _, prog, poly = describe.write(text, role)
        except Limit as e:
            known["stopped"][role] = str(e)
            continue
        known["words"][role] = len(prog.code)
        out += [f"control {k}", draw.text(q).rstrip(), ".", f"program {k}"]
        out += [" ".join(f"{x:x}" for x in f) for f in frames(prog, poly)] + ["."]
    return "\n".join(out) + "\n", known


def play(a):
    seed = value(a.seed)
    part, parts = map(int, a.part.split("/"))
    tasks, known = [], {}
    for i in range(part - 1, a.count, parts):
        t, k = task(seed, i)
        if a.fast and int(k["text"].split("rate")[1].split()[0]) < 400000:
            continue
        tasks.append(t)
        known[i] = k
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("".join(tasks))
        f.flush()
        n = a.runs or os.cpu_count()
        bench = os.path.join(HERE, "obj", "bench")
        runs = [subprocess.Popen([bench, f.name, str(k), str(n)], stdout=subprocess.PIPE, text=True) for k in range(n)]
        out = [r.communicate()[0] for r in runs]
    for line in "".join(out).splitlines():
        r = json.loads(line)
        known[r["id"]].update(r)
    bad = [r.returncode for r in runs if r.returncode]
    with open(a.out, "w") as f:
        for i in sorted(known):
            f.write(json.dumps({**known[i], "seed": seed}) + "\n")
    print(f"{len(known)} protocols of part {a.part} are in {a.out}")
    if bad:
        sys.exit(f"bench ended with {bad}, read its text above")
