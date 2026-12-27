# SPDX-License-Identifier: Apache-2.0
"""any instructions in any order, most of these beside a burst that still runs

a program gets written while a model runs it, so few threads wait for ever. then rtl runs it, and a
replay with clocks of rtl knows what it has to do
"""

import itertools
import random
import time
import traceback

import cover
import fuzz
import fuzz_run
from chip import asm
from compare import WIRE, Bench, Case, on_rtl, replay
from model import Model, Timing

END = 2400          # clocks of one run
NAMES = {f"a{i}": i for i in range(512)}        # a label for each address
KINDS = {"burst": 10, "write": 7, "read": 5, "coding": 4, "wire": 3, "delay": 4, "handler": 3, "guard": 2,
         "stop": 3, "sums": 5, "jump": 2, "loop": 1, "guess": 2, "claim": 1, "pin": 1, "memory": 2, "queue": 2,
         "spawn": 0.1, "tape": 0}


class Writer(Model):
    """writes an instruction as soon as some thread gets there"""

    def __init__(self, r, roots, delays, listener):
        super().__init__([None] * 512, {}, timing=Timing(3, r.choice([3, 5, 8]), r.random()))
        self.r, self.delays, self.listener = r, delays, listener
        self.part = 512 // roots
        self.lines = {}
        outs = r.sample(fuzz.OUTPUTS, len(fuzz.OUTPUTS))
        self.outs = [[outs.pop(), outs.pop()] for _ in range(roots)]
        self.left = [r.randint(30, self.part - 24) for _ in range(roots)]      # instructions to write

    def issue(self, th, c):
        self.write_at(th)
        super().issue(th, c)

    def holds_time(self, th):
        self.write_at(th)
        return super().holds_time(th)

    def write_at(self, th):
        at = th.pc & 511
        if self.code[at] is not None:
            return
        self.root = at // self.part
        self.at, self.th = at, th
        self.left[self.root] -= 1
        if self.left[self.root] < 0 or (at + 14) // self.part != self.root:
            self.close()
        else:
            self.note(at, next((x for x in (self.pick() for _ in range(20)) if x), "cut"))

    def note(self, at, text):
        op, _, rest = text.partition(" ")
        self.lines[at] = text
        self.code[at] = asm.encode(op, rest, NAMES)

    def close(self):
        """ends a thread, with its registers in shared memory"""
        n = self.root * 4
        for i, text in enumerate(["guard off", "idle", "cut", "mode", f"st x, [{n}]", f"st y, [{n + 1}]",
                                  f"st z, [{n + 2}]", "mov x, t", f"st x, [{n + 3}]", "halt"]):
            if self.at + i < 512 and self.code[self.at + i] is None:
                self.note(self.at + i, text)

    def rare(self, chance=0.02):
        return self.r.random() < chance

    def ahead(self, most=5):
        last = (self.root + 1) * self.part - 12
        return f"a{min(self.at + self.r.randint(1, most), max(last, self.at + 1))}"

    def pick(self):
        """an instruction, or none if it would wait for ever"""
        kinds = dict(KINDS)
        if self.root == 0 and self.listener:
            kinds["tape"] = 3
        th, r = self.th, self.r
        if th.word is not None:
            kinds["read"] = 14
        if not th.alone:
            kinds["cut"] = 3
        names, weights = zip(*kinds.items())
        return getattr(self, "a_" + r.choices(names, weights)[0])(r, th)
