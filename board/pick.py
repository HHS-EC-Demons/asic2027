# SPDX-License-Identifier: Apache-2.0
"""picks a placement by hold time between clock regions up to our margin, then by a clock with least to spare, usage pick.py
folder seeds"""

import os
import re
import shutil
import sys

MARGIN = 700        # ps our Makefile sets, already taken off each path between regions
# ps such a path needs by nextpnr's count, from openxc7's measurements at https://github.com/openXC7/nextpnr/pull/336
NEED = {"flip-flops": 500, "memories": 670}

folder, seeds, tries = sys.argv[1], sys.argv[2:], []
for seed in seeds:
    if not os.path.exists(f"{folder}/net_{seed}.fasm"):
        print(f"placement {seed} failed, see pnr_{seed}.log")
        continue
    with open(f"{folder}/pnr_{seed}.log") as f:
        last = {name: (mhz, goal) for name, mhz, goal in re.findall(
            r"Max frequency for clock +'(\S*clkb?)': +([\d.]+) MHz \(\w+ at ([\d.]+) MHz\)", f.read())}      # one clock or two
    spare = min(float(mhz) / float(goal) for mhz, goal in last.values())
    speed = " and ".join(mhz for mhz, _ in last.values()) + " MHz"
    inside, least, short = 99999, dict.fromkeys(NEED, 99999), 0
    with open(f"{folder}/hold_{seed}.tsv") as f:
        next(f)
        for line in f:
            _, to, *_, between, slack = line.rstrip("\n").split("\t")
            if between == "0":
                inside = min(inside, int(slack))
                continue
            kind = "flip-flops" if to.rsplit("/", 1)[1] in ("D", "CE", "SR") else "memories"
            least[kind] = min(least[kind], int(slack) + MARGIN)
            short += int(slack) + MARGIN < NEED[kind]
    tries.append((short, min(least.values()) < MARGIN, -spare, seed, speed))
    print(f"placement {seed} runs at {speed}, spare hold time is at least {inside} ps inside a region, and between regions "
          f"{least['flip-flops']} ps to flip-flops and {least['memories']} ps to memories, with {short} paths too short")
if not tries:
    sys.exit("no placement is left, raise DIV for a slower clock")
short, *_, seed, speed = min(tries)
print(f"placement {seed} is best at {speed}" + ", but a path between regions may fail on a fast chip" * (short > 0))
shutil.copy(f"{folder}/net_{seed}.fasm", f"{folder}/net.fasm")
shutil.copy(f"{folder}/pnr_{seed}.log", f"{folder}/pnr.log")
