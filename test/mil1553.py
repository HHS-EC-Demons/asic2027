# SPDX-License-Identifier: Apache-2.0
"""outside mil-std-1553b stations on one bus, written from its standard, all timing in ps"""

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from chip import SETTLE

HALF = 500_000


def halves(kind, value, spoil=False):
    """kind is c for a command or status, d for data, high bit first and odd parity"""
    first = 1 if kind == "c" else -1
    out = [first] * 3 + [-first] * 3
    bits = [value >> i & 1 for i in range(15, -1, -1)]
    bits.append(1 - sum(bits) % 2 if not spoil else sum(bits) % 2)
    for b in bits:
        out += [1, -1] if b else [-1, 1]
    return out


def parse(levels):
    """words from half bits of one message"""
    assert len(levels) % 40 == 0, f"{len(levels)} half bits"
    out = []
    for i in range(0, len(levels), 40):
        w = levels[i:i + 40]
        kind = "c" if w[0] == 1 else "d"
        value = int("".join("1" if v == 1 else "0" for v in w[6:38:2]), 2)
        assert w == halves(kind, value), "bad word"
        out.append((kind, value))
    return out


class Bus:
    """one pair, seen by each station through a comparator per wire"""

    def __init__(self, chip, gap=60_000):
        self.chip, self.gap = chip, gap
        self.mine = self.theirs = self.level = 0
        self.log = [(0, 0)]     # levels chip sent
        cocotb.start_soon(self.follow())

    async def follow(self):
        while True:
            await self.chip.dut.uo_out.value_change
            now = get_sim_time("ps")
            await Timer(SETTLE, "ps")
            v = self.chip.uo(0) - self.chip.uo(1)
            if v != self.theirs:
                self.theirs = v
                self.log.append((now, v))
                self.settle()

    def drive(self, v):
        self.mine = v
        self.settle()

    def settle(self):
        assert not (self.mine and self.theirs), "two stations talk at once"
        v = self.mine + self.theirs
        if v != self.level:
            cocotb.start_soon(self.cross(self.level, v))
            self.level = v

    async def cross(self, old, new):
        """both comparators rest while a pair crosses zero"""
        if old:
            self.chip.set_ui(0 if old > 0 else 1, 0)
        if new:
            await Timer(self.gap, "ps")
            if self.level == new:
                self.chip.set_ui(0 if new > 0 else 1, 1)

    async def say(self, levels, rate=0.0, jitter=0, seed=1):
        """returns when a last bit had its edge"""
        rng = random.Random(seed)
        half = HALF * (1 + rate)
        start = get_sim_time("ps") + jitter + 1
        last = 0
        for i, v in enumerate(list(levels) + [0]):
            if v != last:
                at = start + i * half + rng.uniform(-jitter, jitter)
                await Timer(max(1, round(at - get_sim_time("ps"))), "ps")
                self.drive(v)
                last = v
        return start + (len(levels) - 1) * half

    async def quiet(self, ps):
        """wait until chip has sent nothing for that long, return its messages since last call"""
        while self.theirs or get_sim_time("ps") - self.log[-1][0] < ps:
            await Timer(100, "ns")
        out, levels, start = [], [], 0
        for (t0, v), (t1, after) in zip(self.log, self.log[1:]):
            if v == 0:
                start = t1
                continue
            n = round((t1 - t0) / HALF)
            assert abs(t1 - t0 - n * HALF) <= 25_000, "edge out of place"
            levels += [v] * n
            if after == 0:
                out.append((start, t1, parse(levels)))
                levels = []
        self.log = self.log[-1:]
        return out
