# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import spi_kinds
import uart
from board import Board
from chip import CLK_PS, fresh

CS, SDA, OUT, SCK = 0, 1, 2, 3


async def on_board(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    return c, b


@cocotb.test()
@cocotb.parametrize(half=[2, 10])
async def display(dut, half):
    c, b = await on_board(dut)
    d = spi_kinds.Display(b, CS, SCK, SDA)
    cocotb.start_soon(d.run())
    await c.run("spi_disp", HALF=half, READ=max(6, half))
    rnd = random.Random(half)
    want = []
    for size in (1, 5, 17):
        words = [rnd.getrandbits(8) | 0x100 for _ in range(size)]
        words[0] = 0x2A
        await uart.feed(c, 0, words[:-1] + [words[-1] | 0x200])
        want += [(w >> 8, w & 255) for w in words]
    await uart.feed(c, 0, [0x0DA, 0x600])
    assert await c.drain(1, 1) == [0x7C]
    await c.push(0, [0x0DC, 0x600, 0x111, 0x222])
    assert await c.drain(1, 1) == [0xF0]
    await c.cycles(4000)
    assert d.words == want + [(0, 0xDA), (0, 0xDC), (1, 0x11), (0, 0x22)]
    assert abs(d.fastest - 2 * half * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(half=[8, 30])
async def three_wire(dut, half):
    c, b = await on_board(dut)
    s = spi_kinds.Sensor(b, CS, SCK, SDA)
    cocotb.start_soon(s.run())
    await c.run("spi3_ctrl", HALF=half)
    await c.push(0, [0x80, 0x300])
    assert await c.drain(1, 1) == [0xE5]
    await c.push(0, [0x2D, 0x108, 0x31, 0x14B])
    await c.push(0, [0xC0 | 0x2D] + [0x200] * 4 + [0x300])
    assert await c.drain(1, 5) == [0x08] + [(i * 29 + 7) & 255 for i in (0x2E, 0x2F, 0x30)] + [0x4B]
    await c.push(0, [0x40 | 0x1E, 1, 2, 0x103, 0x9F, 0x300, 0xA0, 0x300])
    assert await c.drain(1, 2) == [2, 3]
    assert abs(s.fastest - 2 * half * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(mhz=[1, 5])
async def daisy_chain(dut, mhz):
    """chip sits between two other links"""
    c, b = await on_board(dut)
    first = spi_kinds.Link(b, CS, SCK, 21, SDA)
    last = spi_kinds.Link(b, CS, SCK, OUT, 22)
    b.drive(CS, 1, "ctrl")
    b.drive(SCK, 0, "ctrl")
    cocotb.start_soon(first.run())
    cocotb.start_soon(last.run())
    await c.run("spi_link")
    await c.cycles(100)
    half = 500000 // mhz
    rnd = random.Random(mhz)
    held = [0, 0, 0]
    for _ in range(12):
        words = [rnd.getrandbits(16) for _ in range(3)]
        back = []
        b.drive(CS, 0, "ctrl")
        await Timer(400, "ns")
        for w in words:
            v = 0
            for i in reversed(range(16)):
                b.drive(21, w >> i & 1, "ctrl")
                await Timer(half, "ps")
                b.still(22, 5)
                v = v << 1 | b.level[22]
                b.drive(SCK, 1, "ctrl")
                await Timer(half, "ps")
                b.drive(SCK, 0, "ctrl")
            back.append(v)
        await Timer(half, "ps")
        b.drive(CS, 1, "ctrl")
        assert back == held
        assert await c.drain(1, 1) == [words[1]]
        assert (last.latched[-1], first.latched[-1]) == (words[0], words[2])
        held = words
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(mode=[0, 1, 2, 3])
async def low_bit_first(dut, mode):
    c, b = await on_board(dut)
    p = spi_kinds.LowFirst(b, CS, SCK, SDA, OUT, mode)
    # an 8 in INV sends low bit first
    await c.run("spi_ctrl", HALF=8, PHASE=mode & 1, INV=8 + (mode & 2))
    cocotb.start_soon(p.run())
    await c.push(0, [0x01, 0x80, 0x35, 0x1C7])
    assert await c.drain(1, 4) == [0x5A, 0x01, 0x80, 0x35]
    assert p.got == [0x01, 0x80, 0x35, 0xC7]


def words(data):
    data = data + [0] * (len(data) & 1)
    return [a << 8 | b for a, b in zip(data[::2], data[1::2])]


@cocotb.test()
@cocotb.parametrize(step=[2, 5])
async def quad(dut, step):
    c, b = await on_board(dut)
    rnd = random.Random(step)
    data = [rnd.getrandbits(8) for _ in range(256)]
    f = spi_kinds.QuadFlash(b, CS, SCK, [1, 2, 4, 5], data)
    cocotb.start_soon(f.run())
    await c.run("quad_ctrl", LINES=4, STEP=step)
    # address on four lines, then on one
    await c.push(0, [0xEB, 2 | 8 << 8, 0x1234, 0x5600])
    assert await c.drain(1, 8) == words(data[0x56:0x66])
    await c.push(0, [0x16B, 2 | 1 << 8, 0x1234, 0x21])
    assert await c.drain(1, 1) == words(data[0x21:0x23])
    # write enable, then address and 13 bytes on four lines
    new = [rnd.getrandbits(8) for _ in range(13)]
    await c.push(0, [0x06, 0, 0x38, 8] + words([0, 0, 0xF8] + new))
    data[0xF8:0xF8 + 8] = new[:8]
    data[0:5] = new[8:]
    await c.push(0, [0xEB, 2 | 24 << 8, 0, 0xF000])
    assert await c.drain(1, 24) == words((data + data)[0xF0:0xF0 + 48])
    assert f.mem == data and f.writes == 1
    assert f.fastest <= 4 * step * CLK_PS
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(step=[2, 6])
async def dual(dut, step):
    c, b = await on_board(dut)
    rnd = random.Random(step)
    data = [rnd.getrandbits(8) for _ in range(256)]
    f = spi_kinds.QuadFlash(b, CS, SCK, [1, 2, 4, 5], data)
    cocotb.start_soon(f.run())
    await c.run("quad_ctrl", LINES=2, STEP=step)
    for at, n in ((0x40, 1), (0xF1, 24), (0x07, 5)):
        await c.push(0, [0x13B, 2 | n << 8, 0x0042, at])
        assert await c.drain(1, n) == words((data + data)[at:at + 2 * n])
    assert f.fastest <= 2 * step * CLK_PS
    assert not b.clashes
    assert (await c.status())["late"] == 0
