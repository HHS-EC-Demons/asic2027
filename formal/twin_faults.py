#!/usr/bin/env python3
"""changes one operator or constant of our Hardcaml at a time, as Verilog, and counts how many proofs of twin.py fail

usage twin_faults.py SOURCE TWIN.v COUNT
"""

import collections
import contextlib
import io
import multiprocessing
import os
import pathlib
import random
import re
import sys
import tempfile

import twin

SWAPS = {"&": "|", "|": "&", "^": "|", "+": "-", "-": "+", "==": "!=", "<": "<="}


def change(line, roll):
    """says what is wrong with this line now, and gives it, or None if it has nothing to change"""
    if m := re.fullmatch(r"( *assign \S+ = \S+) (&|\||\^|\+|-|==|<) (\S+;)", line):
        return f"{m[2]} became {SWAPS[m[2]]}", f"{m[1]} {SWAPS[m[2]]} {m[3]}"
    if m := re.fullmatch(r"( *assign \S+ =) ~ (\S+;)", line):
        return "~ is gone", f"{m[1]} {m[2]}"
    if m := re.fullmatch(r"( *assign \S+ = \S+ \?) (\S+) : (\S+);", line):
        return "both arms changed places", f"{m[1]} {m[3]} : {m[2]};"
    if m := re.fullmatch(r"( *assign \S+ = \d+'b)([01]+);", line):
        at = roll.randrange(len(m[2]))
        return f"bit {len(m[2]) - 1 - at} of {m[2]} turned", f"{m[1]}{m[2][:at]}{1 - int(m[2][at])}{m[2][at + 1:]};"


def choose(lines, count, roll):
    """takes modules in turn, and copies of a module for each thread slot count as one"""
    spots, module = collections.defaultdict(list), ""
    for n, line in enumerate(lines):
        if m := re.match(r"module (\w+)", line):
            module = re.sub(r"_\d+$", "", m[1])
        elif change(line, roll):
            spots[module].append(n)
    while count and any(spots.values()):
        for module, left in spots.items():
            if left and count:
                n = left.pop(roll.randrange(len(left)))
                yield module, n, *change(lines[n], roll)
                count -= 1


def proof(one, other, slots):
    """why a proof fails, or None"""
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            twin.pair(one, other)
            twin.compare(one, other, slots)
    except SystemExit as failed:
        return ", ".join([str(failed).removeprefix("FAIL "), *re.findall("differs in .*", said.getvalue())])


def judge(folder, path, n, line):
    lines = pathlib.Path(path).read_text().split("\n")
    good = "\n".join(lines)
    lines[n] = line
    bad = "\n".join(lines)
    os.chdir(tempfile.mkdtemp())
    slots = twin.count(good)
    if why := proof(twin.verilog(folder, slots), twin.hardcaml(folder, bad), slots):
        return "caught", why
    if proof(twin.hardcaml(folder, good), twin.hardcaml(folder, bad), 16):
        return "unused", "shows only for a slot number past our last slot"
    return "same", "changes no result, which is proved too"


def main(folder, path, count):
    folder, path = (str(pathlib.Path(p).resolve()) for p in (folder, path))
    lines = pathlib.Path(path).read_text().split("\n")
    faults = [("no", 0, "nothing changed", lines[0]), *choose(lines, int(count), random.Random(5))]
    with multiprocessing.Pool() as pool:
        ends = pool.starmap(judge, [(folder, path, n, line) for _, n, _, line in faults], chunksize=1)
    for (module, n, what, _), (end, why) in zip(faults, ends):
        print(f"{end:6}  {module} line {n + 1}, {what}, {why}")
    if ends[0][0] != "same":
        twin.stop("our proof also fails without a fault")
    many = collections.Counter(end for end, _ in ends[1:])
    print(f"CAUGHT {many['caught']} of {len(faults) - 1} planted faults, {many['same']} change no result and {many['unused']} show only for a slot number past our last slot")


if __name__ == "__main__":
    main(*sys.argv[1:])
