# SPDX-License-Identifier: Apache-2.0
"""outside 93c46 memory and controller, cs 0, di 1, do 2, sk 3, limits from a 5 V data sheet"""

import cocotb
from cocotb.triggers import First, Timer

from board import now

CS, DI, DO, SK = 0, 1, 2, 3


class Over(Exception):
    """select fell"""


class Memory:
    def __init__(self, board, busy_us=100):
        self.b = board
        self.busy = busy_us * 1_000_000
        self.words = [(i * 1021 + 77) & 0xFFFF for i in range(64)]
        self.enabled = False
        self.until = 0              # end of a write in ps
        self.status = False
        self.edge = 0
        self.fastest = 10**12

    async def clock(self):
        """di at next rising sk"""
        b = self.b
        while True:
            await First(b.moved[SK].wait(), b.moved[CS].wait())
            if not b.level[CS]:
                raise Over
            t = now() - self.edge
            self.edge = now()
            assert t >= 249_900, "sk is too fast"
            if b.level[SK]:
                self.fastest = min(self.fastest, t * 2)
                b.still(DI, 100)
                cocotb.start_soon(self.hold(now()))
                return b.level[DI]

    async def hold(self, at):
        await Timer(100, "ns")
        assert self.b.since[DI] <= at, "di moved too soon after sk"

    async def number(self, n):
        v = 0
        for _ in range(n):
            v = v << 1 | await self.clock()
        return v

    async def out(self, v):
        await Timer(200, "ns")
        self.b.drive(DO, v, "mem")

    async def run(self):
        b = self.b
        fell = -10**12
        while True:
            await b.rise(CS)
            assert now() - fell >= 250_000, "select was low too shortly"
            assert b.level[SK] == 0
            self.edge = -10**12
            self.write = None
            if self.status:
                cocotb.start_soon(self.show())
            try:
                await self.selected()
            except Over:
                pass
            fell = now()
            b.drive(DO, None, "mem")
            if self.write:
                self.until = now() + self.busy
                self.status = True
                for a, v in self.write:
                    self.words[a] = v

    async def show(self):
        await Timer(500, "ns")
        while self.b.level[CS] and self.status:
            self.b.drive(DO, int(now() >= self.until), "mem")
            await Timer(100, "ns")

    async def selected(self):
        b = self.b
        while not await self.clock():
            pass
        assert now() >= self.until, "command while busy"
        self.status = False
        b.drive(DO, None, "mem")
        op, a = await self.number(2), await self.number(6)
        await self.act(op, a)
        await self.clock()
        self.write = None
        raise AssertionError("clock after a whole command")

    async def act(self, op, a):
        b, w = self.b, self.words
        if op == 2:
            await self.out(0)
            while True:
                for i in reversed(range(16)):
                    await self.clock()
                    await self.out(w[a] >> i & 1)
                a = (a + 1) & 63
        every = op == 0
        code = a >> 4 if every else op + 4
        v = await self.number(16) if code in (1, 5) else 0xFFFF
        if code in (0, 3):
            self.enabled = code == 3
        elif self.enabled:
            self.write = [(i, v) for i in (range(64) if every else [a])]


class Controller:
    def __init__(self, board, khz):
        self.b = board
        self.half = round(500_000_000 / khz)
        for w in (CS, DI, SK):
            board.drive(w, 0, "ctrl")

    async def tick(self, di):
        """gives do from just before sk rises, which must have settled 200 ns after last rise"""
        b = self.b
        b.drive(DI, di, "ctrl")
        await Timer(self.half, "ps")
        got = b.level[DO]
        settled = b.since[DO] - self.rose <= 200_000 or b.since[DO] < self.rose
        b.drive(SK, 1, "ctrl")
        self.rose = now()
        await Timer(self.half, "ps")
        b.drive(SK, 0, "ctrl")
        return got, settled

    async def command(self, op, a, data=None, read=0):
        b, out = self.b, []
        self.rose = 0
        b.drive(CS, 1, "ctrl")
        await Timer(100, "ns")
        for v in (0, 0, 1, op >> 1, op & 1, *(a >> i & 1 for i in reversed(range(6)))):
            await self.tick(v)
        if data is not None:
            for i in reversed(range(16)):
                await self.tick(data >> i & 1)
        for n in range(read):
            if n == 0:
                assert (await self.tick(0))[0] == 0, "no zero before data"
            bits = [await self.tick(0) for _ in range(16)]
            assert all(ok for _, ok in bits), "do moved later than 200 ns after sk"
            out.append(int("".join(str(v) for v, _ in bits), 2))
        if read:
            # last bit is on do after its own rise
            await Timer(self.half, "ps")
        b.drive(CS, 0, "ctrl")
        await Timer(100, "ns")
        assert not int(b.chip.dut.uio_oe.value) >> DO & 1, "do still driven"
        await Timer(400, "ns")
        return out

    async def ready(self):
        """selects until a write is over, gives time it took in ns"""
        b, start = self.b, now()
        b.drive(CS, 1, "ctrl")
        await Timer(500, "ns")
        assert b.level[DO] == 0, "not busy after a write"
        await b.rise(DO)
        b.drive(CS, 0, "ctrl")
        await Timer(500, "ns")
        return (now() - start) // 1000
