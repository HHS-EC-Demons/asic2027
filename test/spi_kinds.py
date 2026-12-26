# SPDX-License-Identifier: Apache-2.0
"""outside spi parts, a display, a sensor, a shift register link, a quad flash and a low bit first part"""

import cocotb
from cocotb.triggers import First, Timer

from board import now


class Over(Exception):
    """select rose"""


class Part:
    """waits for sck edges while selected, and measures them"""

    low = high = 0              # shortest halves of sck in ns
    before = after = 0          # setup and hold of data in ns

    def __init__(self, board, cs, sck, data):
        self.b, self.cs, self.sck, self.data = board, cs, sck, data
        self.edge = 0
        self.up = 0
        self.rises = 0
        self.fastest = 10**12   # shortest period in ps

    async def run(self):
        while True:
            await self.b.fall(self.cs)
            self.edge, self.up, self.rises = now(), 0, 0
            try:
                await self.frame()
                await self.b.rise(self.cs)
            except Over:
                pass
            self.let_go()
            self.end()

    def let_go(self):
        self.b.drive(self.data, None, "part")

    def end(self):
        pass

    async def to(self, v):
        b = self.b
        while True:
            await First(b.moved[self.sck].wait(), b.moved[self.cs].wait())
            if b.level[self.cs]:
                raise Over
            if b.since[self.sck] == now():
                break
        t = now() - self.edge
        self.edge = now()
        if self.rises:
            assert t >= (self.low if b.level[self.sck] else self.high) * 1000, "sck is too fast"
        if b.level[self.sck]:
            if self.rises:
                self.fastest = min(self.fastest, now() - self.up)
            self.up = now()
            self.rises += 1
        if b.level[self.sck] != v:
            await self.to(v)

    async def take(self, wires):
        """levels at a rising sck, with setup before and hold after"""
        b = self.b
        await self.to(1)
        at = now()
        got = [b.level[w] for w in wires]
        for w in wires:
            assert at - b.since[w] >= self.before * 1000, "data moved too close before sck"
        cocotb.start_soon(self.hold(wires, at))
        return got

    async def hold(self, wires, at):
        await Timer(self.after, "ns")
        for w in wires:
            assert self.b.since[w] <= at, "data moved too close after sck"

    async def byte(self, n=8):
        v = 0
        for _ in range(n):
            v = v << 1 | (await self.take([self.data]))[0]
        return v


class Display(Part):
    """9 bit words, 66 ns a clock to write and 150 ns to read, answers within 50 ns"""

    low = high = 15
    before = after = 10
    ident = {0xDA: 0x7C, 0xDB: 0x89, 0xDC: 0xF0}

    def __init__(self, board, cs, sck, data):
        super().__init__(board, cs, sck, data)
        self.words = []

    async def frame(self):
        assert self.b.level[self.sck] == 0
        while True:
            v = await self.byte(9)
            self.words.append((v >> 8, v & 255))
            if v in self.ident:
                await self.reply(self.ident[v])

    async def reply(self, v):
        self.low = self.high = 60
        for i in reversed(range(8)):
            await self.to(0)
            await Timer(10, "ns")
            self.let_go()
            await Timer(40, "ns")
            assert not int(self.b.chip.dut.uio_oe.value) >> self.data & 1
            self.b.drive(self.data, v >> i & 1, "part")
            await self.to(1)

    def end(self):
        self.low = self.high = 15
