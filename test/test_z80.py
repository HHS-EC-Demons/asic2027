# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import with_timeout

from board import Board
from chip import fresh
from pulse import collect, us
from z80 import INT, KINDS, Cpu

r = random.Random(80)
READ = [0x00, 0xFF, 0x55, 0xAA, *r.randbytes(4)]
WRITTEN = [0x00, 0xFF, 0xA5, *r.randbytes(5)]
VECTOR = 0x40


async def setup(dut, kind):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("z80")
    return c, b, Cpu(b, KINDS[kind])


async def finish(c, b):
    assert not b.clashes, "two sides drove a wire apart"
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(kind=[*KINDS])
async def port(dut, kind):
    """a cpu reads state and bytes, writes bytes and commands, and runs from its memory in between"""
    c, b, cpu = await setup(dut, kind)
    assert await cpu.read(1) == 4
    await c.push(0, READ)
    for v in READ:
        await with_timeout(b.until(INT, 0), 100, "us")
        assert [await cpu.read(1), await cpu.read(0)] == [5, v]
        assert cpu.added <= 8
    assert b.level[INT] and await cpu.read(1) == 4
    for v in WRITTEN:
        await cpu.write(0, v)
    await cpu.write(1, 0x3C)
    assert await collect(c, 1, len(WRITTEN) + 1, every=2) == [*WRITTEN, 0x13C]
    assert await cpu.read(1) == 4
    await finish(c, b)


@cocotb.test()
async def interrupts(dut):
    """each byte asks for one interrupt, a read without a byte changes nothing, a full queue holds a cpu"""
    c, b, cpu = await setup(dut, "z80a")
    await cpu.read(0)
    assert b.level[INT]
    await c.push(0, READ[-2:])
    for v in READ[-2:]:
        await with_timeout(b.until(INT, 0), 100, "us")
        assert await cpu.acknowledge() == VECTOR
        assert b.level[INT]
        await cpu.memory(0, m1=1)
        assert [await cpu.read(1), await cpu.read(0)] == [5, v]
    assert [await cpu.read(0), await cpu.read(1)] == [READ[-1], 4]
    more = [*range(17)]

    async def fill():
        for v in more:
            await cpu.write(0, v)

    task = cocotb.start_soon(fill())
    await us(120)
    assert not task.done()
    assert await collect(c, 1, 17, every=2) == more
    await task
    await finish(c, b)
