#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""counts which broken chips our day one checks would notice, with one net of our finished gates stuck in each

grade.py run <folder with grade, lists.bin and faults.txt> <folder of tapes> <part>/<parts> <out.csv>
grade.py count <same folder> <out.csv ...>
"""

import collections
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

CHECKS = re.findall(r"^@check\(\d+\)\ndef (\w+)", (pathlib.Path(__file__).parent.parent / "first.py").read_text(), re.M)
SIDE = 255                                                                  # copies beside a healthy one


def check_of(tape):
    return re.match(r"[a-z]+", tape)[0]


def noticed(made, tape, faults):
    """faults as text and at which clock of this tape a script notices each"""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(faults) + "\n")
        f.flush()
        done = subprocess.run([str(made / "grade"), str(made / "lists.bin"), f.name, str(tape)], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{tape.name} stopped, {done.stderr}")
    return dict(line.rsplit(" ", 1) for line in done.stdout.splitlines()), done.stderr.strip()


def run(made, tapes, part, out):
    made, (part, parts) = pathlib.Path(made), map(int, part.split("/"))
    left = (made / "faults.txt").read_text().splitlines()
    # a pass takes neighbours on our die, which often belong to one thread
    left = [f for i, f in enumerate(left) if i // SIDE % parts == part]
    tapes = sorted(pathlib.Path(tapes).glob("*.tape"),
                   key=lambda t: (CHECKS.index(check_of(t.stem)), int("0" + re.sub(r"\D", "", t.stem))))
    with open(out, "w") as f, ThreadPoolExecutor(os.cpu_count()) as pool:
        for tape in tapes:
            begin = time.time()
            groups = [left[i:i + SIDE] for i in range(0, len(left), SIDE)]
            found, about = {}, ""
            for some, about in pool.map(lambda g: noticed(made, tape, g), groups):
                found |= some
            left = [fault for fault in left if fault not in found]
            for fault, clock in found.items():
                f.write(f"{fault} {tape.stem} {clock}\n")
            print(f"{tape.stem} noticed {len(found)}, {len(left)} left, {about}, {time.time() - begin:.0f} s", flush=True)
            if not left:
                break
        for fault in left:
            f.write(f"{fault} none 0\n")


def count(made, *files):
    made, ends = pathlib.Path(made), {}
    for path in files:
        for line in open(path):
            net, level, tape, clock = line.split()
            ends[int(net), int(level)] = tape
    every = {tuple(map(int, line.split())) for line in open(made / "faults.txt")}
    if set(ends) != every:
        raise SystemExit(f"{len(every - set(ends))} faults have no end")
    by, seen = collections.Counter(check_of(t) for t in ends.values()), 0
    for name in CHECKS:
        seen += by[name]
        print(f"GRADE {name:7} notices {by[name]:6} more, {seen} of {len(ends)} so far, {100 * seen / len(ends):.2f} percent")
    names = (made / "names.txt").read_text().split("\n")
    print(f"GRADE {by['none']} stay hidden")
    groups = collections.Counter()
    for (net, level), tape in sorted(ends.items()):
        if tape == "none":
            print("HIDDEN", net, level, names[net])
            groups[re.sub(r"\[\d+\]", "[]", names[net]) if not re.fullmatch(r"_\d+_", names[net]) else "no name"] += 1
    for name, n in groups.most_common(60):
        print("GROUP", n, name)


if __name__ == "__main__":
    {"run": run, "count": count}[sys.argv[1]](*sys.argv[2:])
