# SPDX-License-Identifier: Apache-2.0
"""short pulses on pulled up wires, as a real board showed beside edges and at rest"""

import random

import cocotb
from cocotb.triggers import Timer


class Spikes:
    """stands between wires and our chip, i2c wants pulses of up to 50 ns ignored

    gap is a longest time in ns between such a pulse and an edge, a slow rise has long ones"""

    def __init__(self, chip, wires, seed, longest=50, gap=120):
        self.put, self.rnd, self.longest, self.gap = chip.set_uio, random.Random(seed), longest, gap
        self.level = {w: 1 for w in wires}
        self.busy = {w: False for w in wires}   # pulses side by side would last too long
        self.count = 0
        chip.set_uio = self.move
        for w in wires:
            cocotb.start_soon(self.rest(w))

    async def pulse(self, wire, v):
        self.count += 1
        self.put(wire, v)
        await Timer(self.rnd.randint(5, self.longest), "ns")

    def move(self, wire, v):
        if wire in self.level:
            if v == self.level[wire]:
                return
            self.level[wire] = v
            if not self.busy[wire] and self.rnd.random() < 0.25:
                cocotb.start_soon(self.bounce(wire, v))
                return
        self.put(wire, v)

    async def bounce(self, wire, v):
        """a pulse just before an edge or just after one"""
        self.busy[wire] = True
        if self.rnd.random() < 0.5:
            await self.pulse(wire, v)
            self.put(wire, 1 - v)
        else:
            self.put(wire, v)
            await Timer(self.rnd.randint(17, self.gap), "ns")
            await self.pulse(wire, 1 - v)
            self.put(wire, v)
        await Timer(self.rnd.randint(17, self.gap), "ns")
        self.put(wire, self.level[wire])
        self.busy[wire] = False

    async def rest(self, wire):
        while True:
            await Timer(self.rnd.randint(1000, 40000), "ns")
            if not self.busy[wire]:
                self.busy[wire] = True
                await self.pulse(wire, 1 - self.level[wire])
                self.put(wire, self.level[wire])
                await Timer(self.gap, "ns")
                self.busy[wire] = False
