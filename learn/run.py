#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, lets two strangers talk, learns their language from a recording, and puts what came out to an exam

usage run.py paper seed count [--part 1/8] [--out part.json]    without our chip, for quick tries
      run.py table part*.json
"""

import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "invented"), os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
import exam                         # noqa: E402
import talk                         # noqa: E402
from exam import ROLES              # noqa: E402
from lines import Limit             # noqa: E402
from sheet import Mistake           # noqa: E402

ORDER = "learned", "one side", "gave up", "wrong", "stopped"
LIMIT = 300             # seconds a learner may take


def limits(text):
    """what our compiler says to a description, nothing for a role it can write"""
    out = {}
    for role in ROLES:
        try:
            describe.write(text, role)
        except Limit as e:
            out[role] = str(e)
    return out


def learner(lines):
    """a process of its own gets a recording and nothing else, returns a description or a reason"""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, "learn.py"), f.name], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=LIMIT)
        except subprocess.TimeoutExpired:
            return None, f"no result after {LIMIT} seconds"
    if r.returncode:
        return None, r.stdout.strip("# \n") or "crash, " + r.stderr.strip().splitlines()[-1]
    return r.stdout, None


def paper(seed, i):
    """one protocol without our chip"""
    text = draw.text(draw.draw(seed, i))
    lines, side = talk.heard(text, f"{seed}/{i}")
    start = time.time()
    got, why = learner(lines)
    r = {"id": i, "text": text, "learned": got, "why": why, "seconds": round(time.time() - start, 1),
         "words": sum(len(x.split()) for x in lines), "lines": len(lines), "sides": {}, "stopped": limits(text)}
    if got:
        try:
            r["sides"] = exam.paper(text, got, side.scale, f"{seed}/{i}")
            for role, limit in limits(got).items():
                if role not in r["stopped"]:
                    r["sides"].setdefault(role, "our compiler stops, " + limit)
        except Mistake as e:
            r["sides"] = {role: f"nobody can read it, {e}" for role in ROLES}
    return r
