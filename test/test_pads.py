# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import pads
from board import Board
from chip import CLK_PS, fresh


async def on_board(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    return c, b


@cocotb.test()
@cocotb.parametrize(half=[3, 30])
async def shift_registers(dut, half):
    c, b = await on_board(dut)
    out, into = pads.ShiftOut(b), pads.ShiftIn(b)
    await c.run("shift_io", HALF=half)
    cocotb.start_soon(out.run())
    cocotb.start_soon(into.run())
    rnd = random.Random(half)
    sent = []
    for _ in range(12):
        into.inputs = rnd.getrandbits(16)
        sent.append(rnd.getrandbits(16))
        await c.push(0, [sent[-1]])
        assert await c.drain(1, 1) == [into.inputs]
        await c.cycles(half * 4)
    assert out.out == sent
    assert abs(out.fastest - 2 * half * CLK_PS) < 50
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(bits=[8, 16])
async def pad_host(dut, bits):
    c, b = await on_board(dut)
    p = pads.Pad(b, bits)
    await c.run("pad_host", BITS=bits)
    cocotb.start_soon(p.run())
    rnd = random.Random(bits)
    for _ in range(4):
        p.pressed = rnd.getrandbits(bits)
        await c.push(0, [0])
        assert await c.drain(1, 1) == [p.pressed]
    assert all(abs(w - 12_000_000) < 200_000 for w in p.widths) and len(p.widths) == 4
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(bits=[8, 16])
async def pad_device(dut, bits):
    c, b = await on_board(dut)
    b.drive(0, 0, "console")
    b.drive(1, 1, "console")
    await c.run("pad_dev")
    rnd = random.Random(bits)
    for n in (bits, bits, 5, bits + 4, bits):
        buttons = rnd.getrandbits(bits)
        await c.write(0, [buttons if bits == 16 else buttons << 8 | 0xFF])
        want = buttons << 4 | 15
        assert await pads.console(b, n) == want >> (bits + 4 - n)
    assert (await c.status())["late"] == 0
