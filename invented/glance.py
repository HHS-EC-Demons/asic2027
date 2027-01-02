#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays one side many times beside a rival host and beside a plain one, and prints levels of a first wrong play, glance.py seed number role plays"""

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
import run                          # noqa: E402

seed, i, role, plays = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
text = draw.text(draw.draw(seed, i))
lines, prog, poly = describe.write(text, role)
print(text + lines)
load = [f"program {run.ROLES.index(role)}"] + [" ".join(f"{x:x}" for x in f) for f in run.frames(prog, poly)] + ["."]


def play(what):
    n, env = what
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join([f"task {n} {i + 1 + 100003 * n}", "sheet 0", text.rstrip(), ".", *load]) + "\n")
        f.flush()
        return subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True,
                              env={**os.environ, **env}).stdout


with ThreadPoolExecutor(os.cpu_count()) as pool:
    for env in {}, {"WORST": "1"}, {"TURNS": "36", "PORT": "4"}, {"TURNS": "36", "PORT": "4", "WORST": "1"}:
        bad = [(n, json.loads(got)[role]) for n, got in enumerate(pool.map(play, [(n, env) for n in range(plays)])) if json.loads(got)[role]]
        print(env, len(bad), "of", plays, "wrong", bad[:5])
        if bad:
            print(play((bad[0][0], {**env, "TRACE": "1"}))[-9000:])
