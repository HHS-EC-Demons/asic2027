#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""counts languages which our chip learned on a real board, from raw logs in order of our visits, where a first verdict counts

python3 board/heard.py practice docs/bench/bench_acorn_20261231_045425.log
python3 board/heard.py round35297612 LOG LOG LOG --csv docs/heard.csv
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", d) for d in ("learn", "invented", "tools")]
import run                                                          # noqa: E402

ROW = re.compile(r"\[learn\] number (\d+) verdict (one side|gave up|\w+)(.*?) exchanges (\d+) changes (\d+) words (\d+)(?: digest (\w+))? "
                 r"seconds ([\d.]+)(?: why (.*))?$")


def rows(names):
    """a dict for each language with a verdict"""
    out = {}
    for visit, name in enumerate(names, 1):
        with open(name, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = ROW.search(line.rstrip())
                if m and int(m[1]) not in out:
                    told = dict(re.findall(r"(controller|device|control) (\w+)", m[3]))
                    out[int(m[1])] = {"id": int(m[1]), "verdict": m[2], "visit": visit, **told, "exchanges": int(m[4]), "changes": int(m[5]),
                                      "seconds": float(m[8]), "why": m[9] or ""}
    return out


def said(seed, n):
    return {w[0]: w[1:] for w in (line.split() for line in run.drawn(seed, n)["text"].splitlines()) if w}
