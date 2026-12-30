#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""breaks lottery in three ways, each of which must be reported, while answers about all other devices stay equal

a fall is as fast as a rise through first of both real pins here, as on our second acorn, and lottery has to measure this

made    one level of a jtag device lasts 16 clocks longer, as if this computer had other random numbers
sent    one level of a uart changes on its way to this board
told    one digit of our expected answer about a can device changes

usage odd.py log, then words of bench.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402
import lottery  # noqa: E402
import model  # noqa: E402

path, *more = sys.argv[1:]
sys.argv = ["bench.py", "--log", path, "--only", "lottery", *more]
os.environ.pop("LONG", None)
short, made, command, play = lottery.short, lottery.made, lottery.command, lottery.Play


def told(rows, n):
    """one device of each protocol, and a changed answer about one of these"""
    turns = short(rows, n)
    for turn in turns:
        for some in turn:
            if some[0]["kind"] == "can":
                for row in (some[0], *some[0]["others"].values()):
                    row["told"] = f"{int(row['told'], 16) ^ 1:06x}"
    lottery.made = longer
    return turns


def longer(some):
    cases = made(some)
    if some[0]["kind"] == "jtag":
        data = bytearray(cases[0].entries)
        data[3 * 9 + 1] += 1 if data[3 * 9 + 1] < 255 else -1          # 16 clocks
        cases[0] = cases[0]._replace(entries=bytes(data), sum=lottery.summed(bytes(cases[0].order) + bytes(data)))
    return cases


def sent(case, pins, begin, back):
    if case.row and case.row["kind"] == "uart":
        data = bytearray(case.entries)
        data[3 * AT + 2] ^= 1 << case.right[0].wires["data"]
        case = case._replace(entries=bytes(data))
    return command(case, pins, begin, back)


AT = 20                         # this entry of our uart, by which our chip has no name yet
adelaide, model.adelaide = model.adelaide, lambda first: [*adelaide(first), ("soon", 1)]
lottery.short, lottery.command = told, sent
lottery.Play = lambda run, prog, most, lamp, pins: play(run, prog, 60, lamp, pins)
code = bench.main()
with open(path) as f:
    log = f.read()
rows = re.findall(r"\[lottery\] (\w+) \d+ (?:rest|mid traffic) \w+ \w+ (?:right|no name|wrong) \S+ \d+ \w+ (equal|different) (\S+)\n", log)
assert sorted(kind for kind, *_ in rows) == sorted(set(lottery.readers.Nine.kinds) - {"jtag"}), rows
assert {kind: (end, pads) for kind, end, pads in rows if (end, pads) != ("equal", "00/01")} == {
    "uart": ("different", "other"), "can": ("different", "00/01")}, rows
assert len(re.findall(r"\[lottery\] jtag .* not played, our simulation had levels", log)) == 1, "no word about a changed entry"
assert code == 1 and re.search(r"result failed 6 of 8 answers equal, .* pins 00/01, 0 of 2 different ones .*, 1 not played since levels differ", log), log[-2000:]
print("all three breaks are in our raw log, and answers about 6 other devices are equal")
