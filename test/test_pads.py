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


@cocotb.test()
async def playstation_host(dut):
    c, b = await on_board(dut)
    p = pads.PsxPad(b)
    await c.run("psx_host")
    cocotb.start_soon(p.run())
    for p.buttons in (0xFFFF, 0xBFF7, 0x1234):
        await c.push(0, [0x01, 0x42, 0x00, 0x00, 0x100])
        assert await c.drain(1, 5) == [0xFF, 0x41, 0x5A, p.buttons & 255, p.buttons >> 8]
    assert p.heard == [0x01, 0x42, 0, 0, 0] * 3
    # nobody answers for a memory card, so its first byte ends that frame
    await c.push(0, [0x81])
    assert await c.drain(1, 1) == [0x1FF]
    await c.push(0, [0x01, 0x42, 0x00, 0x00, 0x100])
    assert (await c.drain(1, 5))[1] == 0x41
    assert abs(p.fastest - 240 * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[250, 500])
async def playstation_pad(dut, khz):
    c, b = await on_board(dut)
    h = pads.PsxConsole(b, khz)
    await c.run("psx_pad")
    poll = [0x01, 0x42, 0, 0, 0]
    assert await h.frame(poll) == [0xFF, 0x41, 0x5A, 0xFF, 0xFF]
    for v in (0xFFF7, 0x3CA5):
        await c.write(0, [v])
        assert await h.frame(poll) == [0xFF, 0x41, 0x5A, v & 255, v >> 8]
    assert all(2_000 < w < 12_000 for w in h.waits) and len(h.waits) == 12
    # a memory card shares these wires, so this pad stays quiet
    assert await h.frame([0x81, 0x52]) == [0xFF]
    assert await h.frame(poll) == [0xFF, 0x41, 0x5A, 0xA5, 0x3C]
    assert not b.clashes
    assert (await c.status())["late"] == 0
