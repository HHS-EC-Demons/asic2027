# SPDX-License-Identifier: Apache-2.0
"""bus of an outside z80 with its memory, all delays at limits of its ac tables, times in ns"""

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, now

IORQ, RD, WR, M1, A0, INT, WAIT = UI, UI + 1, UI + 2, UI + 3, UI + 4, UO, UO + 1
NAMES = ("t", "a", "m1", "rd", "rd_up", "iorq", "in_rd", "out_wr", "io_up", "wr_up", "d", "hold", "need", "need_m1")
KINDS = {"z80": dict(zip(NAMES, (400, 145, 130, 130, 110, 90, 100, 80, 110, 100, 230, 80, 60, 50))),
         "z80a": dict(zip(NAMES, (250, 110, 100, 95, 85, 75, 85, 65, 85, 80, 150, 60, 50, 35)))}


class Cpu:
    """each cycle starts with a rising clock, and wires may still move after its end"""

    def __init__(self, board, kind):
        self.b, self.k = board, kind
        self.start = 0

    def plan(self, t, *what):
        async def later():
            await Timer(max(1, round(start + t * 1000 - now())), "ps")
            for wire, v in what:
                self.b.drive(wire, v)
        start = self.start
        cocotb.start_soon(later())

    async def until(self, t):
        await Timer(max(1, round(self.start + t * 1000 - now())), "ps")

    def byte(self, need):
        for w in range(8):
            self.b.still(w, need)
        return sum(self.b.level[w] << w for w in range(8))

    async def memory(self, value, m1=0):
        """a fetch or a read from memory, not for our chip"""
        k, t = self.k, self.k["t"]
        self.start, up = now(), (2 if m1 else 2.5) * t
        self.plan(k["a"], (A0, value & 1))
        self.plan(t / 2 + k["rd"], (RD, 0))
        self.plan(t / 2 + k["rd"] + 20, *((w, value >> w & 1) for w in range(8)))
        self.plan(up + k["rd_up"], (RD, 1))
        self.plan(up + k["rd_up"] + 10, *((w, None) for w in range(8)))
        if m1:
            self.plan(k["m1"], (M1, 0))
            self.plan(up + k["m1"], (M1, 1))
        await self.until(up)
        assert self.byte(k["need_m1" if m1 else "need"]) == value and self.b.level[WAIT]
        await self.until((4 if m1 else 3) * t)

    async def waits(self, t):
        """clocks added, /wait is read 70 ns before a falling clock"""
        n = 0
        while True:
            await self.until(t + n * self.k["t"] - 70)
            if self.b.level[WAIT]:
                return n
            n += 1

    async def io(self, a0, value=None):
        k, t = self.k, self.k["t"]
        self.start = now()
        self.plan(k["a"], (A0, a0))
        self.plan(t + k["iorq"], (IORQ, 0))
        if value is None:
            self.plan(t + k["in_rd"], (RD, 0))
        else:
            self.plan(t / 2 + k["d"], *((w, value >> w & 1) for w in range(8)))
            self.plan(t + k["out_wr"], (WR, 0))
        self.added = await self.waits(2.5 * t)
        up = (3.5 + self.added) * t
        self.plan(up + k["io_up"], (IORQ, 1), (RD, 1))
        if value is not None:
            self.plan(up + k["wr_up"], (WR, 1))
            self.plan(up + k["wr_up"] + k["hold"], *((w, None) for w in range(8)))
        await self.until(up)
        got = self.byte(k["need"])
        await self.until(up + t / 2)
        return got

    async def read(self, a0):
        """in a,(n)"""
        await self.memory(0xDB, m1=1)
        await self.memory(0x10 + a0)
        return await self.io(a0)

    async def write(self, a0, value):
        """out (n),a"""
        await self.memory(0xD3, m1=1)
        await self.memory(0x10 + a0)
        await self.io(a0, value)

    async def acknowledge(self):
        k, t = self.k, self.k["t"]
        self.start = now()
        self.plan(k["m1"], (M1, 0))
        self.plan(2.5 * t + k["io_up"], (IORQ, 0))
        up = (4 + await self.waits(3.5 * t)) * t
        self.plan(up + k["io_up"], (IORQ, 1))
        self.plan(up + k["m1"], (M1, 1))
        await self.until(up)
        got = self.byte(k["need_m1"])
        await self.until(up + 2 * t)
        return got
