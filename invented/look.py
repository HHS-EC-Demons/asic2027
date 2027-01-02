#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays protocols of look.txt many times, and tells what wires did in a first wrong play

a line holds seed, number, role, then pairs of old and new text for its program, with _ for a space
"""

import collections
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import asm                          # noqa: E402
import describe                     # noqa: E402
import draw                         # noqa: E402
import run                          # noqa: E402

PLAYS = 1000


def play(k, text, role, prog, poly, trace=False):
    """one play, what went wrong or nothing"""
    out = [f"task {k} {k + 1}", "sheet 0", text.rstrip(), ".", f"program {run.ROLES.index(role)}"]
    out += [" ".join(f"{x:x}" for x in f) for f in run.frames(prog, poly)] + ["."]
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(out) + "\n")
        f.flush()
        env = {**os.environ, **({"TRACE": "1"} if trace else {})}
        got = subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True, env=env).stdout
    return got if trace else json.loads(got).get(role, "")


with open(os.path.join(HERE, "look.txt")) as f:
    rows = [line.split() for line in f if line.strip() and not line.startswith("#")]
shown = set()
for seed, no, role, *swaps in rows:
    text = draw.text(draw.draw(seed, int(no)))
    code, prog, poly = describe.write(text, role)
    for old, new in zip(swaps[::2], swaps[1::2]):
        old, new = old.replace("_", " "), new.replace("_", " ")
        print("changes", code.count(old), "times", old, "to", new)
        code = code.replace(old, new)
    if swaps:
        prog = asm.assemble(code)
    for worst in "", "1":
        os.environ.pop("WORST", 0)
        if worst:
            os.environ["WORST"] = worst
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            whys = list(pool.map(lambda k: play(k, text, role, prog, poly), range(PLAYS)))
        bad = [k for k, why in enumerate(whys) if why]
        print(seed, no, role, *swaps, "worst" if worst else "random", len(bad), "of", PLAYS, "wrong",
              collections.Counter(why.split(" is ")[0] for why in whys if why).most_common(3), flush=True)
        if bad and (seed, no) not in shown:
            shown.add((seed, no))
            print("play", bad[0], whys[bad[0]])
            steps = []
            for line in play(bad[0], text, role, prog, poly, True).splitlines():
                w = line.split()
                if line.startswith("pc "):
                    at = int(w[2])
                    steps.append((int(w[1]), " ".join(w[2:]) + "  " + (prog.lines[at][1].strip() if at < len(prog.lines) else "")))
                elif len(w) == 6 and w[3] == "after":
                    steps.append((int(w[1]), f"            {w[0]} {w[2]} after {w[4]} bits"))
                elif not line.startswith("expect"):
                    print(line)
            for at, what in sorted(steps)[-900:]:
                print("at", at, what)
