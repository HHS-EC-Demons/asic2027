# SPDX-License-Identifier: Apache-2.0

import cocotb

import displays
from board import Board
from chip import CLK_PS, fresh


@cocotb.test()
@cocotb.parametrize(step=[40, 100])
async def tm1637(dut, step):
    c = await fresh(dut)
    b = Board(c)
    d = displays.Tm1637(b)
    cocotb.start_soon(b.run())
    await c.run("tm1637", STEP=step)
    cocotb.start_soon(d.run())
    digits = [0x3F, 0x06, 0xDB, 0x4F, 0x66, 0x6D]
    await c.push(0, [0x340, 0x1C0] + digits[:5] + [digits[5] | 0x200, 0x38D])
    assert await c.drain(1, 9) == [0] * 9
    assert d.ram == digits and d.light == 5
    # one digit at a fixed address, then display off
    await c.push(0, [0x344, 0x1C2, 0x25B, 0x380])
    assert await c.drain(1, 4) == [0] * 4
    assert d.ram == digits[:2] + [0x5B] + digits[3:] and d.light is None
    d.keys = 0xF5
    await c.push(0, [0x142, 0x600])
    assert await c.drain(1, 2) == [0, 0xF5]
    d.deaf = True
    await c.push(0, [0x388])
    assert await c.drain(1, 1) == [1]
    assert not d.errors
    assert abs(d.fastest - 3 * step * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def lcd(dut):
    c = await fresh(dut)
    b = Board(c)
    d = displays.Lcd(b, 1)
    cocotb.start_soon(b.run())
    cocotb.start_soon(d.run())
    # a real display needs 40 ms before its first command
    await c.run("lcd", POWER=1)
    await c.push(0, [0x28, 0x0C, 0x06, 0x01] + [0x100 | ord(x) for x in "asic"])
    while d.ac != 4:
        await c.cycles(5000)
    await c.push(0, [0x80 | 0x40] + [0x100 | ord(x) for x in "2027"])
    await c.push(0, [0x200, 0x80 | 0x26] + [0x100 | ord(x) for x in "wrap"])
    assert await c.drain(1, 1) == [0x44]
    await c.push(0, [0x80 | 0x01, 0x300, 0x300, 0x200])
    assert await c.drain(1, 3) == [ord("s"), ord("i"), 0x03]
    text = "".join(map(chr, d.ram))
    assert text[:4] == "asic" and text[0x26:0x28] == "wr" and text[0x40:0x44] == "ap27"
    assert d.modes == {0x28, 0x0C, 0x06}
    assert not b.clashes
    assert (await c.status())["late"] == 0
