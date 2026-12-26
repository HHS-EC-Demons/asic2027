# SPDX-License-Identifier: Apache-2.0

import cocotb

import sdcard
from board import Board
from chip import CLK_PS, fresh

BLOCK = 256


async def setup(dut, half, **card):
    c = await fresh(dut)
    b = Board(c)
    s = sdcard.Card(b, **card)
    cocotb.start_soon(b.run())
    await c.frame(0xA, addr=0, words=[0x8408, 0, 0x0048, 0])
    await c.run("sd_host", HALF=half)
    cocotb.start_soon(s.run())
    return c, b, s


async def read(c, s, block):
    await c.push(0, [block & 0xFFFF, block >> 16])
    assert await c.drain(1, 1) == [0]
    data = s.data(block)
    assert await c.read(BLOCK, 256) == [a << 8 | b for a, b in zip(data[::2], data[1::2])]


@cocotb.test()
@cocotb.parametrize(half=[3, 8])
async def large_card(dut, half):
    c, b, s = await setup(dut, half)
    assert await c.drain(1, 1) == [0]
    assert [n for n, _ in s.heard] == [0, 8, 59, 55, 41, 55, 41, 58]
    await read(c, s, 0)
    await read(c, s, 0x20304)
    assert s.heard[-1] == (17, 0x20304)
    # damaged data, a missing block, and a block past its end
    s.spoil = 0x0100
    await c.push(0, [9, 0])
    assert await c.drain(1, 1) == [1]
    s.spoil, s.quiet = 0, True
    await c.push(0, [9, 0])
    assert await c.drain(1, 1) == [2]
    s.quiet = False
    await c.push(0, [0, 0x40])
    assert await c.drain(1, 1) == [0x140]
    await read(c, s, 9)
    assert abs(s.fastest - 2 * half * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def small_card(dut):
    """counts in bytes, and takes longer to start"""
    c, b, s = await setup(dut, 4, blocks=False, tries=4)
    assert await c.drain(1, 1) == [0]
    await read(c, s, 0x123)
    assert s.heard[-1] == (17, 0x123 * 512)
    await read(c, s, 1)
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def no_card(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("sd_host")
    assert await c.drain(1, 1) == [3]
