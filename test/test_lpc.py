# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

from board import Board
from chip import fresh
from lpc import LRESET, Device
from pulse import collect, us

r = random.Random(33)
IN, OUT, READ, WRITE, HUB_READ, HUB_WRITE = 0, 2, 4, 6, 13, 14
READS = [(IN, 0x0000, 0x00), (IN, 0x0FFF, 0xFF), (IN, 0x0378, 0x5A),
         (READ, 0x40000000, 0x00), (READ, 0x4FFFFFFF, 0xFF), (READ, 0x4ABCDEF1, 0xC3)]


def ask(kind, addr, data=0):
    """words for queue 0, a count and nibbles"""
    if kind >= HUB_READ:
        out = [kind, 0, *(addr >> 4 * i & 15 for i in reversed(range(7))), 0]
    else:
        out = [0, kind, *(addr >> 4 * i & 15 for i in reversed(range(8 if kind & 4 else 4)))]
    read = kind in (IN, READ, HUB_READ)
    if not read:
        out += [data & 15, data >> 4]
    count = len(out) + 32 * read
    out += [0] * 3
    return [count, *(a << 12 | b << 8 | c << 4 | d for a, b, c, d in zip(*(out[i::4] for i in range(4))))]


async def setup(dut, **device):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    d = Device(b, **device)
    cocotb.start_soon(d.run())
    await c.run("lpc")
    await us(50)
    assert not b.level[LRESET]
    await us(60)
    assert b.level[LRESET]
    return c, b, d


async def finish(c, b):
    assert await c.pull(1) == [None]
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def reads(dut):
    """i/o and memory, first and last addresses, all zeros and all ones"""
    c, b, d = await setup(dut, ports=[x[1:] for x in READS[:3]], memory=[x[1:] for x in READS[3:]])
    for kind, addr, v in READS:
        await c.push(0, ask(kind, addr))
        assert await collect(c, 1, 2, every=2) == [0, v]
    await finish(c, b)


@cocotb.test()
async def writes(dut):
    """bytes go out and come back through a slow device, by both cycles for memory"""
    c, b, d = await setup(dut)
    for to, back, addr, d.syncs in ((WRITE, READ, r.getrandbits(32), [5] * 8 + [0]), (OUT, IN, 0xFFFF, [0]),
                                    (HUB_WRITE, HUB_READ, r.getrandbits(28), [6] * 20 + [0])):
        for v in 0x00, 0xFF, r.getrandbits(8):
            await c.push(0, ask(to, addr, v))
            assert await collect(c, 1, 1, every=2) == [0]
            assert (d.memory if to != OUT else d.ports)[addr] == v
            await c.push(0, ask(back, addr))
            assert await collect(c, 1, 2, every=2) == [0, v]
    await finish(c, b)


@cocotb.test()
async def failures(dut):
    """a device reports an error, nobody answers and our chip stops that cycle by 4 clocks, next one works"""
    c, b, d = await setup(dut, ports={0x80: 0x12, 0x81: 0x34})
    d.absent = {0x81}
    d.syncs = [5, 10]
    await c.push(0, ask(IN, 0x80))
    assert await collect(c, 1, 2, every=2) == [10, 0x12]
    for kind in IN, OUT:
        await c.push(0, ask(kind, 0x81, 0x99))
        assert await collect(c, 1, 1, every=2) == [15]
    d.syncs = [0]
    await c.push(0, ask(IN, 0x80))
    assert await collect(c, 1, 2, every=2) == [0, 0x12]
    assert d.stops == [4, 4] and d.ports == {0x80: 0x12, 0x81: 0x34}
    await finish(c, b)
