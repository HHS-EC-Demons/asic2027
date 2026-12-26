# SPDX-License-Identifier: Apache-2.0
"""outside mdio devices, from ieee 802.3 clauses 22 and 45"""

from cocotb.triggers import Timer

from board import now

MDC, MDIO = 2, 3


class Phy:
    """answers both clauses, and drives as late as clause 22 allows"""

    def __init__(self, board, addr, dev=1, delay_ns=300):
        self.b, self.addr, self.dev, self.delay = board, addr, dev, delay_ns
        self.regs = [(i * 0x1357 + 0x8001) & 0xFFFF for i in range(32)]
        self.mmd = {}
        self.at = 0
        self.last = 0
        self.fastest = 1 << 62
        self.frames = 0

    async def bit(self):
        b = self.b
        await b.rise(MDC)
        self.fastest = min(self.fastest, now() - self.last)
        self.last = now()
        b.still(MDIO, 10)
        v = b.level[MDIO]
        await Timer(10, "ns")
        assert b.level[MDIO] == v, "mdio moved within 10 ns after mdc"
        return v

    async def bits(self, n):
        v = 0
        for _ in range(n):
            v = v << 1 | await self.bit()
        return v

    async def send(self, v, n):
        """each bit follows a rising edge, last one stays for one clock"""
        for i in reversed(range(n)):
            await Timer(self.delay - 10, "ns")
            self.b.drive(MDIO, v >> i & 1, "phy")
            await self.b.rise(MDC)
            self.last = now()
            await Timer(10, "ns")
        await Timer(self.delay - 10, "ns")
        self.b.drive(MDIO, None, "phy")

    async def run(self):
        while True:
            ones = 0
            while True:
                if await self.bit():
                    ones += 1
                elif ones >= 32:
                    break
                else:
                    ones = 0
            old, op = await self.bits(1), await self.bits(2)
            phy, reg = await self.bits(5), await self.bits(5)
            if phy != self.addr or (not old and reg != self.dev):
                continue
            self.frames += 1
            if op & 2:
                await self.bit()
                if old:
                    v = self.regs[reg]
                else:
                    v = self.mmd.get(self.at, 0)
                    self.at += op == 2
                await self.send(v, 17)
                continue
            assert await self.bits(2) == 2, "bad turnaround"
            v = await self.bits(16)
            if old:
                self.regs[reg] = v
            elif op:
                self.mmd[self.at] = v
            else:
                self.at = v


class Station:
    """reads just before each rising edge"""

    def __init__(self, board, mhz):
        self.b, self.half = board, round(500000 / mhz)
        board.drive(MDC, 0, "sta")

    async def clock(self, v=None):
        b = self.b
        b.drive(MDIO, v, "sta")
        await Timer(self.half, "ps")
        got = b.level[MDIO]
        if v is None:
            b.still(MDIO, 10)
        b.drive(MDC, 1, "sta")
        await Timer(self.half, "ps")
        b.drive(MDC, 0, "sta")
        return got

    async def send(self, v, n):
        for i in reversed(range(n)):
            await self.clock(v >> i & 1)

    async def frame(self, start, op, phy, reg, data=None, ones=32):
        """data to write, or None to read, which gives turnaround bit and data"""
        await self.send((1 << ones) - 1, ones)
        await self.send(start << 12 | op << 10 | phy << 5 | reg, 14)
        if data is not None:
            await self.send(2, 2)
            await self.send(data, 16)
            return None
        await self.clock()
        ta = await self.clock()
        v = 0
        for _ in range(16):
            v = v << 1 | await self.clock()
        return ta, v
