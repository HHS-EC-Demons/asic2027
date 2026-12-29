#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""hides one right name from our script, which must count one miss, go on, and leave all about it in its raw log

usage miss.py log, then words of bench.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402

path, *more = sys.argv[1:]
sys.argv = ["bench.py", "--log", path, "--only", "nine,reply", *more]
said, turns = checks.nine_said, []


def once(got):
    turns.append(got)
    return None if len(turns) == 2 else said(got)


checks.nine_said = once
code = bench.main()
with open(path) as f:
    log = f.read()
rows = dict(re.findall(r"\[(\w+)\] result (.*)", log))
right = [tuple(map(int, v)) for v in re.findall(r"(\d+) of (\d+)", rows["nine"])]
assert code == 1 and rows["nine"].startswith("failed") and sum(n - good for good, n in right) == 1, rows
assert sum(n for _, n in right) == len(turns) > 4 and rows["reply"].startswith("passed"), rows
kept = [re.search(rf"\[nine\] miss, {what} (.*)", log)[1].split() for what in ("words", "data words from 128", "tape", "clocks and levels")]
assert "'version':" in kept[0] and all(len(v) > 15 for v in kept), kept
print("one miss was counted, later parts ran, and words, status and levels are in our raw log")
