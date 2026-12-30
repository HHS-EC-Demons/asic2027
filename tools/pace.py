#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells how late each burst of a program may start, without a run

A ready thread gets its turn after at most 13 others, which formal/core_props.svh proves as none_passed_over. So a longest path
of instructions from one event to a next burst gives a bound which holds beside any programs. A fork takes every other clock
while it copies, so beside threads which fork again and again a turn may last twice as long.

python3 tools/pace.py programs/jtag_tap.s         # how fast this program may talk, and a path which decides
python3 tools/pace.py programs/jtag_tap.s 48      # longest path to a burst on line 48
python3 tools/pace.py programs/*.s                # a table of all programs
"""

import collections
import os
import sys

import asm

X, Y, Z, P, Q, IO, H, MODE, GUARD, ZERO = (asm.REGS[r] for r in "x y z p q io h mode guard zero".split())
KEPT = (X, Y, Z, P, Q, H, MODE, GUARD)          # registers whose values matter here
TRIGGER = {v: k for k, v in asm.TRIG.items()}
TIMED, EDGES = ("p", "q", "high"), ("rise", "fall", "edge")
BUSY, FORKS = asm.SLOTS, 2 * asm.SLOTS          # clocks a turn may take beside 13 others
MHZ = 60
UNKNOWN = "a delay from memory"     # taken for long enough
NONE = frozenset()
ON_TIME = 0, NONE
ENDLESS = 65535                                 # an event as late as this counts as one without a bound
MOST = 40                                       # values followed at one place, then a register counts as unknown
RAISES = 60                                     # a bound raised as often as this never settles


class Step:
    """one instruction, taken apart"""

    def __init__(self, w):
        self.w, self.kind, self.op = w, w >> 30, w >> 26 & 15
        self.a, self.into, self.fixed, self.v = w >> 17 & 15, w >> 21 & 15, w >> 25 & 1, w & 0xFFFF
        system = self.op if self.kind == 3 else None
        self.burst, self.sync, self.idle, self.spawns = self.kind == 0, system == 12, system == 11, system == 7
        self.held = {1: "slots", 4: "a queue", 5: "a queue", 7: "slots"}.get(system)
        store = self.kind == 1 and self.op == 12
        self.alone = system in (3, 4, 5, 6, 7, 10, 13) or store and not w >> 9 & 1      # stands still while rivals live
        self.place = (w >> 9 & 1, w & 511) if self.kind == 1 and self.op in (11, 12) and not w >> 16 & 1 else None
        touched = set()
        if self.burst:
            self.stream, self.rounds = w >> 28 & 1, (w >> 24 & 15) + 1
            events = [e for e in (w >> 12 & 4095, w & 4095) if e >> 9]
            self.steps = [TRIGGER[e >> 9] for e in events]
            self.get, self.put = any(e >> 8 & 1 for e in events), any(e >> 5 & 7 in (1, 2) for e in events)
            self.claims, self.edges = any(e & 7 for e in events), any(e >> 9 in (4, 5, 6) for e in events)
            self.first = "now" if w >> 29 & 1 else self.steps[0]
            first = next((t for t in [self.first] + self.steps[1:] if t != "now"), None)
            self.edge = first if first in EDGES else None       # what this burst looks for as soon as it starts
        elif self.kind == 1:
            touched = {self.a, self.into if self.op < 12 else ZERO, ZERO if self.fixed else self.v & 7}
        elif self.kind == 2:
            self.claim, self.cond, self.to = w >> 29 & 1, w >> 26 & 7, w & 511
            self.n = (w >> 21 & 31) << 8 | w >> 9 & 255
            touched = {self.a}
        else:
            touched = {self.a, self.into}
        self.io = IO in touched


def value(s, regs):
    """what a compute instruction gives, if all it needs is known"""
    a, b = regs.get(s.a, None if s.a != ZERO else 0), s.v if s.fixed else regs.get(s.v & 7)
    if s.op == 0:
        return b
    if s.op == 4 and s.fixed and s.v == 0:
        return a
    if a is None or b is None or s.op > 7:
        return None
    return [None, a + b, a - b, a & b, a | b, a ^ b, a << (b & 15), a >> (b & 15)][s.op] & 0xFFFF
