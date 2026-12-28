#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""hides drawn protocols on four wires one by one, and our chip has to name each

usage name.py hide seed count [--part 1/8] [--out names.json]
      name.py table names*.json [--csv names.csv]
tools/which.py writes programs, each knows a few protocols, and a host loads one after another
"""

import argparse
import collections
import csv
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from run import HERE, Limit, draw, frames, value
import which


def library(seed, count):
    """all programs and sheets as bench.cpp reads these, and who has no guess

    a tenth more protocols come from another seed, no program knows these and no name fits"""
    guesses, unknown, out = [], {}, []
    for i in range(count):
        text = draw.text(draw.draw(seed, i))
        try:
            guesses.append(which.Guess(text, i))
        except Limit as e:
            unknown[i] = text, str(e)
    for some in which.rounds(guesses):
        _, prog, poly = which.program(some)
        out.append(f"program {which.patience(some)} " + " ".join(str(g.tag) for g in some))
        out += [" ".join(f"{x:x}" for x in f) for f in frames(prog, *poly)] + ["."]
    sheets = {g.tag: (g.frames, g.text) for g in guesses}
    sheets |= {count + i: (0, draw.text(draw.draw(f"{seed}/others", i))) for i in range(count // 10)}
    for i, (needs, text) in sheets.items():
        out += [f"sheet {i} {needs}", text.rstrip(), "."]
    return "\n".join(out) + "\n", sheets, unknown


def hide(a):
    seed = value(a.seed)
    text, sheets, unknown = library(seed, a.count)
    part, parts = map(int, a.part.split("/"))
    print(f"{a.count - len(unknown)} protocols of {a.count} in {text.count('program ')} programs", flush=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f, open(a.out, "w") as out:
        f.write(text)
        f.flush()

        def one(i):
            r = subprocess.run([os.path.join(HERE, "obj", "bench"), "search", f.name, str(i)], stdout=subprocess.PIPE, text=True)
            return json.loads(r.stdout) if not r.returncode else {"id": i, "result": f"bench ended with {r.returncode}"}
        with ThreadPoolExecutor(a.runs or os.cpu_count()) as pool:
            for r in pool.map(one, sorted(sheets)[part - 1::parts]):
                needs, sheet = sheets[r["id"]]
                print(json.dumps(r), flush=True)
                out.write(json.dumps({**r, "seed": seed, "needs": needs, "text": sheet}) + "\n")
        for i in range(part - 1, a.count, parts):
            if i in unknown:
                out.write(json.dumps({"id": i, "seed": seed, "result": "no guess", "why": unknown[i][1], "text": unknown[i][0]}) + "\n")
