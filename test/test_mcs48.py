# SPDX-License-Identifier: Apache-2.0
"""outside cpu and program memory of an 8048 bus, times from intel's data sheet for a 6 mhz crystal

ale is high for 400 ns, an address is there 150 ns before ale falls and 80 ns after, and psen is low for 700 ns
a cpu takes its byte 950 ns after an address came and 500 ns after psen fell, and wants its bus back after 200 ns
"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import fresh

DATA = range(8)
EDGES = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0xFF, 0x00]


def content(n):
    r = random.Random(n)
    return EDGES + [r.getrandbits(8) for _ in range(n - len(EDGES))]


async def bench(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    return c, b


def driven(c):
    """bus wires held by our chip"""
    return int(c.dut.uio_oe.value) & 0xFF


class Rom:
    """4 kbyte, with wrong levels until 490 ns after psen fell"""
    ALE, PSEN, HIGH = UO, UO + 1, range(UO + 2, UO + 6)

    def __init__(self, chip, board, data):
        self.c, self.b, self.data = chip, board, data
        self.fetches = []
        self.starts = []
        cocotb.start_soon(self.run())

    def put(self, v):
        for i in DATA:
            self.b.drive(i, None if v is None else v >> i & 1, "rom")

    def address(self):
        return sum(self.b.level[w] << i for i, w in enumerate([*DATA, *self.HIGH]))

    async def run(self):
        b = self.b
        while True:
            await b.rise(self.ALE)
            self.starts.append(now())
            await b.fall(self.ALE)
            assert now() - self.starts[-1] >= 400_000
            for w in [*DATA, *self.HIGH]:
                b.still(w, 150)
            a = self.address()
            await Timer(80, "ns")
            assert self.address() == a, "address left too soon"
            await b.fall(self.PSEN)
            t = now()
            assert not driven(self.c)
            self.put(~self.data[a])
            await Timer(490, "ns")
            self.put(self.data[a])
            await b.rise(self.PSEN)
            assert now() - t >= 699_000 and self.address() >> 8 == a >> 8
            self.fetches.append(a)
            await Timer(20, "ns")
            self.put(None)


def reads():
    """blocks as first address and count, over ends of a page, of a bank and of all memory"""
    return (0, 8), (0x0FE, 5), (0x7FE, 4), (0xFFF, 2), (0x5A5, 33)


def fetched():
    data = content(4096)
    return [(a & 0xFFF, data[a & 0xFFF]) for at, n in reads() for a in range(at, at + n)]


@cocotb.test()
async def mcs48_cpu(dut):
    c, b = await bench(dut)
    rom = Rom(c, b, content(4096))
    await c.run("mcs48_cpu")
    want = iter(fetched())
    for at, n in reads():
        await c.push(0, [at, n])
        assert await c.drain(1, n) == [next(want)[1] for _ in range(n)], hex(at)
    assert rom.fetches == [a for a, _ in fetched()]
    # 2.5 us for each fetch of a block
    for i in range(7):
        assert rom.starts[i + 1] - rom.starts[i] <= 2_500_000
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def mcs48_cpu_alone(dut):
    # nothing on this bus, so pull ups give 0xff
    c, _ = await bench(dut)
    await c.run("mcs48_cpu")
    await c.push(0, [0x123, 3])
    assert await c.drain(1, 3) == [0xFF] * 3


class Cpu:
    """each cycle takes 2.5 us at 6 mhz, and all times stretch with a slower crystal"""
    A8, ALE, PSEN, A9, A10 = range(UI, UI + 5)

    def __init__(self, chip, board, mhz):
        self.c, self.b, self.k = chip, board, 6000 / mhz
        board.drive(self.ALE, 0)
        board.drive(self.PSEN, 1)
        self.put(None)
        self.high(0)

    def put(self, v):
        for i in DATA:
            self.b.drive(i, None if v is None else v >> i & 1, "cpu")

    def high(self, a):
        for i, w in enumerate((self.A8, self.A9, self.A10)):
            self.b.drive(w, a >> 8 + i & 1)

    async def at(self, ns):
        """goes on at this time in a cycle"""
        await Timer(self.start + round(ns * self.k) - now(), "ps")

    def bus(self):
        return sum(self.b.level[i] << i for i in DATA)

    async def cycle(self, a, psen=700):
        """gives a byte and which wires our chip held, with psen low for some ns or not at all"""
        self.start = now()
        self.b.drive(self.ALE, 1)
        self.put(~a)
        self.high(~a)
        await self.at(250)
        self.put(a)
        self.high(a)
        await self.at(400)
        self.b.drive(self.ALE, 0)
        await self.at(480)
        self.put(None)
        got = None
        if psen:
            await self.at(700)
            assert not driven(self.c)
            self.b.drive(self.PSEN, 0)
            if psen < 700:
                await self.at(700 + psen)
                self.b.drive(self.PSEN, 1)
            else:
                await self.at(1200)
                got = self.bus(), driven(self.c)
                await self.at(1400)
                assert self.bus() == got[0]
                self.b.drive(self.PSEN, 1)
                await self.at(1600)
                assert not driven(self.c)
        await self.at(2490)
        assert not driven(self.c)
        await self.at(2500)
        return got


def cycles():
    """addresses with length of psen, some for other memory and some without a fetch"""
    r = random.Random(48)
    yield from ((a, 700) for a in [*range(8), 0x0FF, 0x100, 0x1FF, 0x200, 0x2FF, 0x300, 0x3FF])
    for _ in range(100):
        yield r.randrange(1024), 700
    for a in 0x400, 0x401, 0x7FF:
        yield a, 700
        yield a & 0x3FF, 700
    # a program inside this cpu, or one which reads data memory
    for a in 0x155, 0x0AA, 0x2AA:
        yield a, 0
        yield a ^ 0x3FF, 0
        yield a, 700


def answered():
    data = content(1024)
    return [(a, 0xFF if a & 0x400 else data[a]) for a, psen in cycles() if psen]


@cocotb.test()
@cocotb.parametrize(mhz=[6.3, 2])
async def mcs48_mem(dut, mhz):
    c, b = await bench(dut)
    data = content(1024)
    await c.write(0, [data[i] | data[i + 512] << 8 for i in range(512)])
    u = Cpu(c, b, mhz)
    await c.run("mcs48_mem")
    want = iter(answered())
    for a, psen in cycles():
        got = await u.cycle(a, psen)
        if psen:
            assert got == (next(want)[1], 0 if a & 0x400 else 0xFF), hex(a)
    # short pulses of psen, which only have to leave a next cycle alone
    for width in 100, 200, 300, 400:
        await u.cycle(0x2AA, width)
        assert (await u.cycle(0x155))[0] == data[0x155]
    assert not b.clashes
    assert (await c.status())["late"] == 0
