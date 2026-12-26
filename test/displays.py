# SPDX-License-Identifier: Apache-2.0
"""outside display parts, a tm1637 on two wires and an hd44780 on seven"""

import cocotb
from cocotb.triggers import First, Timer

from board import now


class Tm1637:
    """clk 0, dio 1, open drain, low bit first, holds dio low for a ninth clock as its answer"""

    def __init__(self, board, clk=0, dio=1):
        self.b, self.clk, self.dio = board, clk, dio
        self.ram = [0] * 6
        self.at = 0
        self.step = True
        self.light = None           # brightness 0 to 7 once switched on
        self.keys = 0xFF
        self.fastest = 10**12
        self.deaf = False
        self.errors = []

    def pull(self, v):
        self.b.drive(self.dio, None if v else 0, "tm")

    async def run(self):
        """one step per change of a wire"""
        b = self.b
        up = down = moved = -10**12
        bits, first, reading, state = [], True, False, "idle"
        while True:
            await First(b.moved[self.clk].wait(), b.moved[self.dio].wait())
            t, c, d = now(), b.level[self.clk], b.level[self.dio]
            if b.since[self.dio] == t:
                moved = t
                if c:                   # a start or a stop
                    state, first, reading, bits = ("idle" if d else "bits"), True, False, []
                    if not d:
                        up = t
                continue
            if c:
                if t - down < 400_000:
                    self.errors.append("clk low too short")
                if t - moved < 100_000:
                    self.errors.append("dio setup")
                self.fastest = min(self.fastest, t - up)
                up = t
                if state == "bits":
                    bits.append(d)
                continue
            if t - up < 400_000:
                self.errors.append("clk high too short")
            down = t
            if state == "ack":
                self.pull(1)
                state, bits = "bits", []
                if reading:
                    self.pull(self.keys & 1)
            elif state == "bits" and len(bits) == 8:
                v = sum(x << i for i, x in enumerate(bits))
                if reading:
                    reading = False
                    self.pull(1)
                    state = "idle"
                    continue
                state = "ack"
                if not self.deaf:
                    self.pull(0)
                reading = self.byte(v, first)
                first = False
            elif state == "bits" and reading:
                self.pull(self.keys >> len(bits) & 1)

    def byte(self, v, first):
        """true if a byte of keys follows"""
        if not first:
            self.ram[self.at] = v
            if self.step:
                self.at = (self.at + 1) % 6
        elif v >> 6 == 1:
            self.step = not v & 4
            return v & 3 == 2
        elif v >> 6 == 3:
            self.at = v & 7
        elif v >> 6 == 2:
            self.light = v & 7 if v & 8 else None
        return False
