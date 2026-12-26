# SPDX-License-Identifier: Apache-2.0
"""outside end of a smart card contact, from iso 7816-3 for t=0 characters"""

import cocotb
from cocotb.triggers import First, Timer

from line import Line


class Contact:
    """pulled up i/o wire shared with chip, one outside party with bit time etu in ps"""

    def __init__(self, chip, dut):
        self.chip, self.low, self.etu = chip, False, None
        self.line = Line(self.level, dut.uio_out, dut.uio_oe)
        cocotb.start_soon(self.follow(dut))

    def level(self):
        return 0 if self.low else self.chip.uio_level(0)

    def settle(self):
        self.line.note()
        self.chip.set_uio(0, self.level())

    async def follow(self, dut):
        while True:
            await First(dut.uio_out.value_change, dut.uio_oe.value_change)
            self.settle()

    def drive(self, v):
        self.low = not v
        self.settle()

    async def etus(self, n):
        await Timer(round(n * self.etu), "ps")

    async def send(self, v, spoil=False):
        """one character, true when chip took it without an error signal"""
        ones = bin(v).count("1") & 1
        bits = [0] + [(v >> i) & 1 for i in range(8)] + [ones ^ spoil]
        for b in bits:
            self.drive(b)
            await self.etus(1)
        self.drive(1)
        await self.etus(1)              # look at 11 bits after start
        ok = self.level() == 1
        await self.etus(1 if ok else 2)
        return ok

    async def receive(self, refuse=False, wait=60):
        """one character, with start time and parity verdict"""
        t = 0
        while self.level():
            await self.etus(0.02)
            t += 0.02
            assert t < wait, "nothing sent"
        start = self.line.times[-1]
        v = 0
        await self.etus(0.49)
        assert self.level() == 0
        for i in range(9):
            await self.etus(1)
            v |= self.level() << i
        good = bin(v).count("1") % 2 == 0
        await self.etus(1)              # 10.5 bits after start
        if refuse:
            self.drive(0)
            await self.etus(1.5)
            self.drive(1)
        else:
            assert self.level() == 1
        return v & 255, good, start
