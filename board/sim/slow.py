#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants four faults in check tight, each in a side of its own, which must report these and no other

simple   our compiler counts no time, so our chip gets a simple program which is too slow for this protocol
word     one bit of a word turns on its way to our host
silent   our program never starts
read     memory holds another word than our host wrote there

usage slow.py log, then words of bench.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402
import describe  # noqa: E402
import ears  # noqa: E402
import pair  # noqa: E402
import tight  # noqa: E402

path, *more = sys.argv[1:]
FAULTS = {(107, "device"): "word", (119, "controller"): "silent", (119, "device"): "read", (802, "device"): "simple"}
SAID = {"simple": "wrong", "word": "wrong", "silent": "missing", "read": "wrong"}
RIGHT = [210]
sys.argv = ["bench.py", "--log", path, "--only", "tight", "--numbers", ",".join(map(str, sorted({n for n, _ in FAULTS} | set(RIGHT)))), *more]
text, once, faults = pair.protocols(checks.asset("invented/draw.py"), tight.SEED)[0], tight.Play.once, dict(FAULTS)


def simple(n, side):
    """a program of our compiler with its count of time taken away"""
    count, describe.timing = describe.timing, lambda *_: None
    try:
        return describe.write(text(n), side, (0,))[1:]
    finally:
        describe.timing = count


class Planted(tight.Wires):
    def runs(self, judge, q):
        if self.fault == "simple":
            prog, poly = simple(*self.side)
            q = {**q, "code": prog.code, "poly": poly, "data": [d for d in q["data"] if d[0] < tight.PLACES] + sorted(prog.data.items())}
        return super().runs(judge, q)

    def once(self, q, data, poly):
        seen, words = super().once(q, data, poly)
        return seen, [words[0] ^ 1, *words[1:]] if self.fault == "word" and words else words

    def asked(self, some):
        if self.fault == "silent":
            some.remove(ears.framed(0x60, 0, 0))
        if self.fault == "read":
            some[2:2] = [ears.framed(0x20, 0, 5, *(self.image[5] ^ 1).to_bytes(2, "big"))]
        return super().asked(some)


def marked(play, n, side, judge, **control):
    play.wires.side, play.wires.fault = (n, side), None if control else faults.pop((n, side), None)
    return once(play, n, side, judge, **control)


tight.Wires, tight.Play.once = Planted, marked
code = bench.main()
with open(path) as f:
    log = f.read()
rows = {(int(n), side): verdict for n, side, verdict in re.findall(r"\[tight\] number (\d+) side (\w+) .* verdict (\w+)", log)}
known = tight.rows(checks.asset("tight.csv").decode())
due = {(n, side): SAID.get(FAULTS.get((n, side)), "right") for n in {n for n, _ in FAULTS} | set(RIGHT) for side in tight.SIDES
       if getattr(known[n], side) == "tight"}
assert not faults and rows == due, rows
assert code == 1 and re.search(r"\[tight\] result failed .* 3 wrong, 1 missing, ", log), log[-3000:]
print(f"all {len(FAULTS)} faults are in our raw log, and {len(due) - len(FAULTS)} other sides are right")
