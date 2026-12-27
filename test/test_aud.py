# SPDX-License-Identifier: Apache-2.0
"""outside debugger and traced processor on a superh aud port in branch trace mode

a size nibble 8 to 11 with naudsync high means 1, 2, 4 or 8 address nibbles with naudsync low, low one first,
upper nibbles stay as in last address sent in full, a next branch cuts one short, and 3 is sent between them
"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import CLK_PS, fresh


def size(old, new):
    """nibbles needed, as a power of 2"""
    d = old ^ new
    return 3 if d >> 16 else 2 if d >> 8 else 1 if d >> 4 else 0


def branches(seed, n):
    r = random.Random(seed)
    a, out = 0, []
    for _ in range(n):
        a ^= r.getrandbits(r.choice([1, 4, 8, 12, 16, 32]))
        out.append(a)
    return out


EDGES = [0, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFF0, 0xFFFFFF0F, 0xFFFF0000, 0x00010000, 0, 0x12345678, 0x1234A678]


class Debugger:
    def __init__(self, board, low, high):
        self.b, self.low, self.high = board, low, high
        self.got, self.sizes = [], []

    async def run(self):
        b = self.b
        last, nibbles, want = 0, [], 0
        await b.fall(UO)
        while True:
            fell = now()
            await b.rise(UO)
            rose = now()
            assert rose - fell == self.low * CLK_PS, "audck is uneven"
            for w in range(UO + 1, UO + 6):
                b.still(w, 15)
            v = sum(b.level[UO + 2 + i] << i for i in range(4))
            if not b.level[UO + 1]:
                assert want, "naudsync fell without a size"
                nibbles.append(v)
            else:
                assert len(nibbles) == want, "wrong count of nibbles"
                if want:
                    at = 4 * want
                    last = last >> at << at | sum(n << 4 * i for i, n in enumerate(nibbles))
                    self.got.append(last)
                    self.sizes.append(want)
                assert v == 3 or v >> 2 == 2, f"bad nibble {v}"
                nibbles, want = [], 0 if v == 3 else 1 << (v & 3)
            await b.fall(UO)
            assert now() - rose == self.high * CLK_PS
            assert not any(rose < b.since[w] < now() for w in range(UO + 1, UO + 6)), "moved while audck is high"


class Port:
    """sends from a list, new bits come as audck falls"""

    def __init__(self, board, period):
        self.b, self.period = board, period
        self.todo = []
        self.last = 0
        self.show(1, 3)
        board.drive(UI, 1)

    def show(self, sync, v):
        self.b.drive(UI + 1, sync)
        for i in range(4):
            self.b.drive(i, v >> i & 1)

    def branch(self, a, only=8):
        """another branch comes after only so many nibbles"""
        n = size(self.last, a)
        self.todo += [(1, 8 | n)] + [(0, a >> 4 * i & 15) for i in range(min(only, 1 << n))]
        if only >= 1 << n:
            self.last = a

    async def run(self):
        half = self.period // 2
        while True:
            self.b.drive(UI, 1)
            await Timer(half, "ps")
            self.b.drive(UI, 0)
            self.show(*self.todo.pop(0) if self.todo else (1, 3))
            await Timer(self.period - half, "ps")


def pairs(words):
    return [h << 16 | w for h, w in zip(words[::2], words[1::2])]


@cocotb.test()
@cocotb.parametrize(high=[3, 1])
async def aud_trace(dut, high):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    low = 3 if high == 3 else 2
    await c.run("aud_trace", HIGH=high, LOW=low)
    d = Debugger(b, low, high)
    cocotb.start_soon(d.run())
    want = EDGES + branches(high, 30)
    for i in range(0, len(want), 8):
        await c.push(0, [h for a in want[i:i + 8] for h in (a >> 16, a & 0xFFFF)])
        await Timer(60, "us")
    assert d.got == want
    assert d.sizes == [1 << size(p, q) for p, q in zip([0] + want, want)]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(period=[50_000, 100_000, 400_000])
async def aud_probe(dut, period):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    p = Port(b, period)
    await c.run("aud_probe")
    cocotb.start_soon(p.run())
    await Timer(10, "us")
    # no rest between addresses, which is as close as branches can get
    want = EDGES + branches(period, 30)
    for i in range(0, len(want), 10):
        for a in want[i:i + 10]:
            p.branch(a)
        assert pairs(await c.drain(0, 20, 20000)) == want[i:i + 10]
    # each length of an address which another branch cuts short
    for n in range(1, 8):
        p.branch(0xCAFE0000 + n, n)
        p.branch(0x7654321F ^ n)
        p.branch(p.last ^ 0xA500, min(n, 3))
        p.branch(p.last ^ 0x10)
        assert pairs(await c.drain(0, 4, 20000)) == [0x7654321F ^ n, 0x7654320F ^ n]
    await Timer(20, "us")
    assert await c.pull(0) == [None]
    assert (await c.status())["late"] == 0
