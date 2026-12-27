# SPDX-License-Identifier: Apache-2.0
"""a device on a low pin count bus by revision 1.1 of its specification, which takes levels at each rising clock"""

from cocotb.triggers import Timer

from board import UO, now

LCLK, LFRAME, LRESET, LAD = UO, UO + 1, UO + 2, range(4)


class Stop(Exception):
    """/lframe went low inside a cycle"""


class Device:
    def __init__(self, board, memory=(), ports=()):
        self.b, self.memory, self.ports = board, dict(memory), dict(ports)
        self.syncs = [0]        # its answers, waits first
        self.absent = set()     # addresses of nobody
        self.stops = []

    async def clock(self):
        await self.b.fall(LCLK)
        t = now()
        await self.b.rise(LCLK)
        assert now() - t >= 11000
        for w in (*LAD, LFRAME):
            self.b.still(w, 7)
        return sum(self.b.level[w] << w for w in LAD)

    async def take(self):
        v = await self.clock()
        if not self.b.level[LFRAME]:
            raise Stop
        return v

    async def give(self, v):
        """levels come 11 ns after a rising clock, a host sees them at next one"""
        await Timer(11, "ns")
        for w in LAD:
            self.b.drive(w, v >> w & 1)
        assert await self.take() == v

    async def number(self, n):
        v = 0
        for _ in range(n):
            v = v << 4 | await self.take()
        return v

    async def cycle(self, start):
        if start in (13, 14):           # firmware hub, device 0 and one byte
            read, store = start == 13, self.memory
            assert await self.take() == 0
            addr = await self.number(7)
            assert await self.take() == 0
        else:
            kind = await self.take()
            assert start == 0 and kind in (0, 2, 4, 6)
            read, store = not kind & 2, self.memory if kind & 4 else self.ports
            addr = await self.number(8 if kind & 4 else 4)
        data = store.get(addr, 0xFF) if read else await self.take() | await self.take() << 4
        assert await self.take() == 15
        await self.take()
        assert not int(self.b.chip.dut.uio_oe.value) & 15, "a host still drives"
        if addr in self.absent:
            while True:
                await self.take()
        for v in self.syncs:
            await self.give(v)
        store[addr] = data
        if read:
            await self.give(data & 15)
            await self.give(data >> 4)
        await self.give(15)
        await Timer(11, "ns")
        for w in LAD:
            self.b.drive(w, None)

    async def run(self):
        while True:
            start = await self.clock()
            if self.b.level[LFRAME]:
                continue
            assert self.b.level[LRESET]
            try:
                await self.cycle(start)
            except Stop:
                n = 1
                while await self.clock() == 15 and not self.b.level[LFRAME]:
                    n += 1
                self.stops.append(n)
