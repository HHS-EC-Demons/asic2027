#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants eight faults in check pair, each in a protocol of its own, which must report these and no other, and then plays each
of these protocols once more without a fault

swapped  our first chip has uio0 and uio1 on each other's joined wire
program  one word of a program changes
answer   our script expects another word than our device has to send
heard    our script expects another word than our controller has to send
stuck    a joined wire stays low
asleep   our second chip stays in reset
apart    our device drives a wire low which our controller drives high
both     both programs come from a description with a mistake, so all words are right and only levels tell

usage wrong.py log, then words of bench.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bench  # noqa: E402
import checks  # noqa: E402
import pair  # noqa: E402
import asm  # noqa: E402

path, *more = sys.argv[1:]
FAULTS = {690: "swapped", 952: "program", 441: "answer", 326: "heard", 958: "stuck", 778: "asleep", 857: "apart", 69: "both"}
RIGHT = [267, 589]
sys.argv = ["bench.py", "--log", path, "--only", "pair", "--numbers", ",".join(map(str, sorted([*FAULTS, *RIGHT]))), *more]
faults, talk, begin, say = dict(FAULTS), pair.Play.talk, pair.Talk.begin, pair.Talk.say


def marked(play, n):
    fault, text = faults.pop(n, None), play.text
    if fault == "both":
        play.text = lambda n: re.sub(r"(?m)^order +low$", "order high", text(n))
    got = talk(play, n)
    play.text = text
    got.s, got.fault = pair.Sheet(text(n)), fault
    return got


def planted(self):
    b, data = self.both.b, self.s.wires.index("data")
    for i, pin in enumerate(pair.JOINED[:2]):
        b.join(f"uio{i}", pair.JOINED[1 - i] if self.fault == "swapped" else pin)
    if self.fault == "program":
        prog = self.programs[0][0]
        at = next(i for i, w in enumerate(prog.code) if w == asm.assemble("mov io, 19626").code[0])     # its lead
        prog.code[at] = asm.assemble("mov io, 19627").code[0]
    begin(self)
    if self.fault == "stuck":
        b.show(pair.JOINED[data], "low")
    if self.fault == "asleep":
        b.show(pair.AWAKE, "low")
    if self.fault == "apart":
        self.two.stop()
        self.two.load(asm.assemble(f"wire out=uio{data}\ndo 1 {{ now: d0 }}\nloop: jmp loop"), 0)
        self.two.start()


def other(self, *args):
    state, got, due, dues = say(self, *args)
    if self.fault == "answer":
        due = [due[0] ^ 1, *due[1:]]
    if self.fault == "heard":
        dues = [*dues[:-1], dues[-1] ^ 1]
    return state, got, due, dues


pair.Play.talk, pair.Talk.begin, pair.Talk.say = marked, planted, other
pair.Play.damaged = lambda *_: None
code = bench.main()
with open(path) as f:
    log = f.read()
rows = {int(n): what for n, *what in re.findall(
    r"\[pair\] (\d+) \w+ (works|wrong|stopped) exchanges \d+ words \d+ driven apart (\d) levels (\w+)", log)}
again = {int(n): what for n, *what in re.findall(r"\[pair\] (\d+) once more (\w+) exchanges \d levels (\w+)", log)}
seen = {"apart": ["wrong", "1", "none"], "both": ["works", "0", "wrong"], None: ["works", "0", "right"]}
assert not faults and rows == {n: seen.get(FAULTS.get(n), ["wrong", "0", "none"]) for n in [*FAULTS, *RIGHT]}, rows
assert again == {n: ["works", "right"] for n in FAULTS}, again
assert code == 1 and f"result failed {len(RIGHT) + 1} of {len(rows)} protocols work, {len(FAULTS) - 1} wrong" in log, log[-3000:]
print(f"all {len(FAULTS)} faults are in our raw log, both other protocols work, and each protocol works once its fault is gone")
