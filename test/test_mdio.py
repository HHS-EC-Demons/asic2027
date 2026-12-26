# SPDX-License-Identifier: Apache-2.0

import cocotb

import mdio
from board import Board
from chip import fresh


def head(start, op, phy, reg):
    return start << 14 | op << 12 | phy << 7 | reg << 2 | 2


@cocotb.test()
@cocotb.parametrize(half=[30, 12])
async def mdio_controller(dut, half):
    c = await fresh(dut)
    b = Board(c)
    phy = mdio.Phy(b, 9)
    cocotb.start_soon(b.run())
    cocotb.start_soon(phy.run())
    await c.run("mdio_ctrl", HALF=half)
    await c.push(0, [head(1, 1, 9, 4), 0xBEEF])
    assert await c.drain(1, 1) == [0]
    assert phy.regs[4] == 0xBEEF
    await c.push(0, [head(1, 2, 9, 4), head(1, 2, 9, 31)])
    assert await c.drain(1, 4) == [0, 0xBEEF, 0, phy.regs[31]]
    # nobody at this address
    await c.push(0, [head(1, 2, 10, 4)])
    assert await c.drain(1, 2) == [1, 0xFFFF]
    # clause 45 address, write, then address again with two reads that step it
    await c.push(0, [head(0, 0, 9, 1), 0xC000, head(0, 1, 9, 1), 0x1234])
    assert await c.drain(1, 2) == [0, 0]
    phy.mmd[0xC001] = 0x8765
    await c.push(0, [head(0, 2, 9, 1), head(0, 3, 9, 1), head(0, 3, 9, 1)])
    assert await c.drain(1, 6) == [0, 0x1234, 0, 0x8765, 0, 0x8765]
    assert phy.frames == 8 and not b.clashes
    assert abs(phy.fastest - 2 * half * 16666) <= 20
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(mhz=[1, 2.5])
async def mdio_target(dut, mhz):
    c = await fresh(dut)
    b = Board(c)
    s = mdio.Station(b, mhz)
    cocotb.start_soon(b.run())
    await c.run("mdio_phy")
    await c.write(0, [0x100 + i for i in range(32)])
    # clause 22, frames follow each other with no idle clocks
    assert await s.frame(1, 2, 5, 2) == (0, 0x102)
    await s.frame(1, 1, 5, 2, 0xFFFF)
    await s.frame(1, 1, 5, 31, 0x7E57)
    assert await s.frame(1, 2, 5, 2) == (0, 0xFFFF)
    assert await s.frame(1, 2, 5, 31) == (0, 0x7E57)
    # other addresses and short preambles get no answer
    assert await s.frame(1, 2, 4, 2) == (1, 0xFFFF)
    assert await s.frame(1, 2, 21, 2) == (1, 0xFFFF)
    await s.send(0, 3)
    assert await s.frame(1, 2, 5, 2, ones=31) == (1, 0xFFFF)
    # clause 45, with a read that steps its address
    await s.frame(0, 0, 5, 3, 0x4010)
    await s.frame(0, 1, 5, 3, 0xAA55)
    await s.frame(0, 0, 5, 3, 0x4011)
    await s.frame(0, 1, 5, 3, 0x0FF0)
    await s.frame(0, 0, 5, 3, 0x4010)
    assert await s.frame(0, 2, 5, 3) == (0, 0xAA55)
    assert await s.frame(0, 3, 5, 3) == (0, 0x0FF0)
    assert await s.frame(0, 3, 5, 3) == (0, 0x0FF0)
    assert await s.frame(0, 3, 5, 4) == (1, 0xFFFF)
    assert await c.read(2, 1) == [0xFFFF]
    assert not b.clashes
