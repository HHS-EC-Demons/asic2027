# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import microwire
from board import Board
from chip import CLK_PS, fresh

READ, WRITE, ERASE = 2, 1, 3
ENABLE, DISABLE, CLEAR, FILL = 0x30, 0x00, 0x20, 0x10
START, DATA, GET, WAIT = 0x100, 0x200, 0x400, 0x800


@cocotb.test()
@cocotb.parametrize(half=[15, 30])
async def microwire_controller(dut, half):
    c = await fresh(dut)
    b = Board(c)
    m = microwire.Memory(b)
    cocotb.start_soon(b.run())
    await c.run("microwire_ctrl", HALF=half)
    cocotb.start_soon(m.run())

    def cmd(op, a, flags=0):
        return START | op << 6 | a | flags

    want = list(m.words)
    await c.push(0, [cmd(READ, a, GET) for a in (0, 63, 21)])
    assert await c.drain(1, 3) == [want[0], want[63], want[21]]
    # memory ignores a write until writes are enabled
    await c.push(0, [cmd(WRITE, 5, DATA), 0x1234, cmd(READ, 5, GET)])
    assert await c.drain(1, 1) == [want[5]]
    await c.push(0, [cmd(0, ENABLE), cmd(WRITE, 5, DATA | WAIT), 0xA5C3, cmd(READ, 5, GET)])
    assert await c.drain(1, 2) == [1, 0xA5C3]
    await c.push(0, [cmd(ERASE, 6, WAIT), cmd(READ, 6, GET), cmd(READ, 7, GET)])
    assert await c.drain(1, 3) == [1, 0xFFFF, want[7]]
    await c.push(0, [cmd(0, FILL, DATA | WAIT), 0x0FF1, cmd(READ, 40, GET), cmd(0, DISABLE)])
    assert await c.drain(1, 2) == [1, 0x0FF1]
    await c.cycles(half * 40)
    assert not m.enabled
    assert abs(m.fastest - 2 * half * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[500, 1000, 2000])
async def microwire_target(dut, khz):
    c = await fresh(dut)
    b = Board(c)
    h = microwire.Controller(b, khz)
    cocotb.start_soon(b.run())
    rnd = random.Random(khz)
    want = [rnd.getrandbits(16) for _ in range(64)]
    await c.write(0, want)
    await c.run("microwire_mem", BUSY=12000)
    assert await h.command(READ, 9, read=1) == [want[9]]
    assert await h.command(READ, 62, read=4) == want[62:] + want[:2]
    await h.command(WRITE, 9, data=0x5A5A)
    assert await h.command(READ, 9, read=1) == [want[9]]
    await h.command(0, ENABLE)
    await h.command(WRITE, 9, data=0x1CE5)
    assert 190_000 < await h.ready() < 210_000
    await h.command(ERASE, 10)
    # nothing gets through while busy
    await h.command(WRITE, 11, data=0)
    await h.ready()
    want[9], want[10] = 0x1CE5, 0xFFFF
    assert await h.command(READ, 8, read=4) == want[8:12]
    await h.command(0, DISABLE)
    await h.command(ERASE, 12)
    assert await h.command(READ, 12, read=1) == [want[12]]
    await h.command(0, ENABLE)
    await h.command(0, FILL, data=0x7001)
    await h.ready()
    assert await c.read(0, 64) == [0x7001] * 64
    await h.command(0, CLEAR)
    await h.ready()
    assert await h.command(READ, 33, read=1) == [0xFFFF]
    assert (await c.status())["late"] == 0
