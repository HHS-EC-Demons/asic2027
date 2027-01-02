#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""prints last clocks of each trace a failed proof left, one row for each signal

usage trace.py FOLDER [CLOCKS]
"""

import pathlib
import re
import sys


def read(path):
    """names and values of each signal of our top module at each rise of clk"""
    names, now, rows, depth = {}, {}, [], 0
    lines = iter(path.read_text().splitlines())
    for line in lines:
        part = line.split()
        if line.startswith("$scope"):
            depth += 1
        elif line.startswith("$upscope"):
            depth -= 1
        elif line.startswith("$var") and depth == 1:
            names.setdefault(part[3], part[4])
        elif line.startswith("$enddefinitions"):
            break
    clk = next((code for code, name in names.items() if name == "clk"), None)
    for line in lines:
        if line.startswith("#"):
            if now.get(clk) == "0":         # levels have settled half a clock after a rise
                rows.append(dict(now))
        elif found := re.match(r"b(\S+) (\S+)$", line):
            now[found[2]] = f"{int(found[1], 2):x}" if set(found[1]) <= {"0", "1"} else "x"
        elif line:
            now[line[1:]] = line[0]
    return {name: [row.get(code, "") for row in rows] for code, name in names.items()}


count = int(sys.argv[2]) if len(sys.argv) > 2 else 18
for path in sorted(pathlib.Path(sys.argv[1]).glob("**/*.vcd")):
    print(path)
    for name, row in sorted(read(path).items()):
        if not name.startswith(("_", "$", "smt_")):
            print(f"{name:22}", " ".join(f"{v:>5}" for v in row[-count:]))
