# SPDX-License-Identifier: Apache-2.0
"""outside sda2506 memory and controller, steps and 10 to 20 ms from a data sheet, clk near 100 kHz

no source at hand gave limits around clk, so this takes 2.5 us for each
"""

import random

import cocotb
from cocotb.triggers import First, Timer

from board import Board, now
from chip import CLK_PS, fresh

CE, DATA, CLK = 0, 1, 3
ERASE, WRITE = 0x80, 0x180
EDGE = 2_500_000                # ps


def low_first(bits):
    return sum(v << i for i, v in enumerate(bits))


class Memory:
    """takes bits while ce is high and acts while ce is low"""

    def __init__(self, board, ms):
        self.b, self.ms = board, ms
        r = random.Random(ms)
        self.bytes = [r.getrandbits(8) for _ in range(128)]
        self.edge = 0
        self.fastest = 10**12

    async def clock(self):
        """next change of clk, or None once ce moves"""
        b = self.b
        ce = b.level[CE]
        await First(b.moved[CE].wait(), b.moved[CLK].wait())
        if b.level[CE] != ce:
            assert not b.level[CLK] and now() - self.edge >= EDGE, "ce moved near clk"
            self.edge = now()
            return None
        t = now() - self.edge
        assert t >= EDGE, "clk is too fast"
        self.fastest = min(self.fastest, t * 2)
        self.edge = now()
        return b.level[CLK]

    async def steady(self):
        t = now()
        self.b.still(DATA, EDGE // 1000)
        await Timer(EDGE - 1000, "ps")
        assert self.b.since[DATA] <= t, "data moved too soon after clk"

    async def run(self):
        b = self.b
        await b.until(CE, 1)
        while True:
            bits = []
            while (clk := await self.clock()) is not None:
                if clk:
                    bits.append(b.level[DATA])
                    cocotb.start_soon(self.steady())
            assert len(bits) in (8, 16), f"control word of {len(bits)} bits"
            a = low_first(bits[-8:-1])
            await (self.change(a, bits) if bits[-1] else self.show(a))
            b.drive(DATA, None, "mem")

    async def show(self, a):
        n = 0
        while (clk := await self.clock()) is not None:
            if not clk:
                await Timer(EDGE - 1000, "ps")
                bit = self.bytes[a] >> n & 1 if n < 8 else 1
                self.b.drive(DATA, None if bit else 0, "mem")
                n += 1

    async def change(self, a, bits):
        b = self.b
        erase = b.level[DATA]
        assert await self.clock() == 1 and await self.clock() == 0, "no start pulse"
        assert b.level[DATA] == erase and b.since[DATA] < self.edge - 2 * EDGE
        t = now()
        assert await self.clock() is None, "clk during a change"
        assert now() - t >= self.ms * 999_900_000, "ce was low too shortly"
        self.bytes[a] = 0xFF if erase else self.bytes[a] & low_first(bits[:8])


class Controller:
    def __init__(self, board, high, low):
        self.b, self.high, self.low = board, high, low
        board.drive(CE, 1)
        board.drive(CLK, 0)

    async def pulse(self):
        await Timer(self.low, "ns")
        self.b.drive(CLK, 1)
        await Timer(self.high, "ns")
        self.b.drive(CLK, 0)

    async def send(self, v, n):
        for i in range(n):
            self.b.drive(DATA, v >> i & 1)
            await self.pulse()
        await Timer(self.low, "ns")

    async def ce(self, v):
        self.b.drive(CE, v)
        await Timer(self.low, "ns")

    async def read(self, a, n=8):
        b, bits = self.b, []
        await self.send(a, 8)
        b.drive(DATA, None)
        await self.ce(0)
        for _ in range(n):
            await self.pulse()
            await Timer(2500, "ns")
            bits.append(b.level[DATA])
        await self.ce(1)
        assert b.level[DATA] == 1, "data is still driven"
        return low_first(bits)

    async def change(self, a, us, v=None, extra=0):
        """erases, or writes v after some bits which a memory has to forget"""
        erase = v is None
        await self.send(0x5A, extra)
        if erase:
            await self.send(a | 0x80, 8)
        else:
            await self.send(0x8000 | a << 8 | v, 16)
        self.b.drive(DATA, int(erase))
        await self.ce(0)
        await self.pulse()
        await Timer(us, "us")
        await self.ce(1)


@cocotb.test()
@cocotb.parametrize(prog=[1, 20])
async def sda2506_controller(dut, prog):
    c = await fresh(dut)
    b = Board(c)
    m = Memory(b, prog)
    cocotb.start_soon(b.run())
    cocotb.start_soon(m.run())
    await c.run("sda2506_ctrl", PROG=prog)
    old = list(m.bytes)
    if prog > 1:                # one erase at its real length
        await c.push(0, [77 | ERASE, 77])
        await Timer(19, "ms")
        assert await c.drain(1, 2) == [1, 0xFF]
    else:
        await c.push(0, [0, 127, 85, 5 | ERASE, 5, 5 | WRITE, 0xA5, 5])
        assert await c.drain(1, 7, 10000) == [old[0], old[127], old[85], 1, 0xFF, 1, 0xA5]
        # without an erase a write only adds zeros
        await c.push(0, [6 | WRITE, 0x3C, 6, 7 | WRITE, 0, 7, 8 | WRITE, 0xFF, 8, 4])
        assert await c.drain(1, 7, 10000) == [1, old[6] & 0x3C, 1, 0, 1, old[8], old[4]]
    assert abs(m.fastest - 600 * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(high=[2500, 10000])
async def sda2506_target(dut, high):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    h = Controller(b, high, 5000)
    r = random.Random(high)
    want = [r.getrandbits(8) for _ in range(128)]
    want[3], want[4] = 0, 0xFF
    await c.write(0, want)
    await c.run("sda2506_mem", PROG=1)
    for a in (3, 4, 0, 127, 64):
        assert await h.read(a) == want[a]
    await h.change(9, 1010)
    assert await h.read(9) == 0xFF
    await h.change(9, 1010, 0x96)
    await h.change(10, 1010, 0x0F, extra=5)
    want[9], want[10] = 0x96, want[10] & 0x0F
    # ce rises before a change is over, and in a byte
    await h.change(11, 900)
    assert await h.read(127, 3) == want[127] & 7
    for a in (9, 10, 11):
        assert await h.read(a) == want[a]
    assert await c.read(0, 128) == want
    assert (await c.status())["late"] == 0
