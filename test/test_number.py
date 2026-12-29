# SPDX-License-Identifier: Apache-2.0
"""digits and other drawings on unknown wires, chip must miss no byte, name each digit and say that others are none"""

import cocotb
from cocotb.triggers import Timer

import i2c
import uart
from chip import fresh
from test_identify import spi_frame, verdict

# 16 rows of 16 dots, leftmost dot is a high bit
DIGITS = [
    [0x0000, 0x07E0, 0x0FF0, 0x1818, 0x300C, 0x300C, 0x200C, 0x6004, 0x6004, 0x2004, 0x300C, 0x300C, 0x1818, 0x1C38, 0x0FF0, 0x03C0],
    [0x0000, 0x00C0, 0x01C0, 0x07C0, 0x0EC0, 0x08C0, 0x00C0, 0x00C0, 0x0080, 0x0180, 0x0180, 0x0180, 0x0180, 0x0180, 0x0180, 0x0180],
    [0x07C0, 0x1FE0, 0x1830, 0x3010, 0x3018, 0x0010, 0x0030, 0x0070, 0x00E0, 0x01C0, 0x0380, 0x0700, 0x0E00, 0x1FFE, 0x3FFC, 0x0000],
    [0x0700, 0x1FE0, 0x7870, 0x2030, 0x0030, 0x0070, 0x07E0, 0x07C0, 0x03F0, 0x0030, 0x0018, 0x0018, 0x4038, 0x78F0, 0x3FE0, 0x0600],
    [0x0040, 0x00C0, 0x0180, 0x0300, 0x0718, 0x0E18, 0x1C30, 0x3830, 0x3FFE, 0x3FFC, 0x00C0, 0x00C0, 0x0180, 0x0180, 0x0100, 0x0000],
    [0x0000, 0x07FC, 0x0FF8, 0x0C00, 0x0C00, 0x1800, 0x1FE0, 0x1FF0, 0x0018, 0x0018, 0x0008, 0x0018, 0x0038, 0x7870, 0x3FE0, 0x0700],
    [0x0018, 0x0078, 0x01E0, 0x0380, 0x0700, 0x0E00, 0x0C00, 0x19E0, 0x1FF8, 0x3E1C, 0x1C0C, 0x180C, 0x1C0C, 0x0FF8, 0x07F0, 0x0000],
    [0x0000, 0x0FF8, 0xFFF8, 0x0030, 0x0030, 0x0060, 0x0060, 0x00C0, 0x00C0, 0x0080, 0x0180, 0x0180, 0x0100, 0x0300, 0x0300, 0x0300],
    [0x0180, 0x0FE0, 0x1C78, 0x1818, 0x1818, 0x1E38, 0x0FF0, 0x03E0, 0x0F70, 0x1C18, 0x300C, 0x300C, 0x300C, 0x1E38, 0x0FF0, 0x0000],
    [0x0000, 0x07E0, 0x1FF0, 0x3838, 0x3018, 0x6038, 0x70F8, 0x3FF0, 0x1F30, 0x0060, 0x0060, 0x00C0, 0x01C0, 0x0180, 0x0300, 0x0200],
]

# a scribble, a smile, a letter and two digits beside each other
OTHERS = [
    [0x0000, 0x4036, 0xD036, 0x786C, 0x6C6C, 0x36D8, 0x3BD8, 0x19B0, 0x0DF0, 0x0F60, 0x0770, 0x0658, 0x07CC, 0x07C0, 0x0180, 0x0180],
    [0x07E0, 0x0FF0, 0x381C, 0x300C, 0x6666, 0x6666, 0x4662, 0xC003, 0x4C32, 0x6C36, 0x6FF6, 0x77EE, 0x381C, 0x1FF8, 0x07E0, 0x0000],
    [0x0180, 0x0180, 0x03C0, 0x03C0, 0x03C0, 0x0660, 0x0660, 0x0C30, 0x0C30, 0x0FF0, 0x1818, 0x1818, 0x300C, 0x300C, 0x2004, 0x0000],
    [0x0810, 0x1838, 0x387C, 0x78C6, 0x7986, 0x180C, 0x180C, 0x181C, 0x1038, 0x1030, 0x3060, 0x30C0, 0x31C0, 0x3380, 0x33FE, 0x21FC],
]


def drawn(rows):
    return [b for row in rows for b in (row >> 8, row & 255)]


async def named(c, digit):
    """last word of queue 1 says which digit our chip saw, or 10 for none"""
    assert await c.drain(1, 1, tries=4000) == [0x8000 | digit]
    assert (await c.tape())["lost"] == 0
    assert await c.pull(1) == [None]


@cocotb.test()
@cocotb.parametrize(case=[(0, 0, 460800, 0), (1, 3, 230400, 1), (7, 2, 115200, 0)])
async def names_uart(dut, case):
    digit, wire, baud, flip = case
    c = await fresh(dut)
    c.set_uio(wire, 1 ^ flip)
    await c.run("number")
    data = list(b"hi chip ") + drawn(DIGITS[digit])
    cocotb.start_soon(uart.send(lambda v: c.set_uio(wire, v ^ flip), data, baud))
    assert await verdict(c) == ("uart", wire, baud, bool(flip))
    assert await c.drain(1, len(data), tries=4000) == data
    await named(c, digit)


@cocotb.test()
async def names_late(dut):
    """a sender may stay silent for longer than all rounds take"""
    c = await fresh(dut)
    await c.run("number")
    await Timer(6, "ms")
    data = list(b"hi chip ") + drawn(DIGITS[7])
    cocotb.start_soon(uart.send(lambda v: c.set_uio(2, v), data, 460800))
    assert await verdict(c) == ("uart", 2, 460800, False)
    assert await c.drain(1, len(data), tries=4000) == data
    await named(c, 7)


@cocotb.test()
@cocotb.parametrize(other=range(len(OTHERS)))
async def names_none(dut, other):
    c = await fresh(dut)
    c.set_uio(2, 1)
    await c.run("number")
    data = list(b"hi chip ") + drawn(OTHERS[other])
    cocotb.start_soon(uart.send(lambda v: c.set_uio(2, v), data, 460800))
    assert await verdict(c) == ("uart", 2, 460800, False)
    assert await c.drain(1, len(data), tries=4000) == data
    await named(c, 10)


@cocotb.test()
@cocotb.parametrize(case=[(2, 1, 2, 400), (3, 3, 0, 100)])
async def names_i2c(dut, case):
    digit, scl, sda, khz = case
    c = await fresh(dut)
    bus = i2c.Bus(c, scl, sda)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(i2c.Memory(bus, 0x50).run())
    ctrl = i2c.Controller(bus, khz)
    await c.run("number")
    data = [0xA0, 0x00] + drawn(DIGITS[digit])

    async def page():
        await ctrl.start()
        for b in data:
            assert await ctrl.write(b)
        await ctrl.stop()

    cocotb.start_soon(page())
    assert await verdict(c) == ("i2c", scl, sda)
    assert await c.drain(1, len(data), tries=4000) == [0x200 | 0xA0 << 1] + [b << 1 for b in data[1:]]
    await named(c, digit)


@cocotb.test()
@cocotb.parametrize(case=[(4, 0, 1, 2, 3, 0), (5, 3, 0, 1, 2, 1), (6, 1, 2, 3, 0, 2), (8, 2, 3, 0, 1, 3), (9, 0, 3, 1, 2, 0)])
async def names_spi(dut, case):
    digit, cs, sck, mosi, miso, mode = case
    c = await fresh(dut)
    c.set_uio(sck, mode >> 1)
    await c.run("number")
    hello = [(0x9F, 0xFF), (0, 0xEF), (0, 0x40), (0, 0x18)], [(0x06, 0xFF)], [(0x05, 0xFF), (0, 0)]
    page = [(0x02, 0xFF)] + [(b, 0xFF) for b in [0, 0, 0] + drawn(DIGITS[digit])]

    async def talk():
        for f in hello:
            await spi_frame(c, cs, sck, mosi, miso, mode, f, 500)
        await Timer(600, "us")      # a page has more changes than our recorder holds, so a guess must win first
        await spi_frame(c, cs, sck, mosi, miso, mode, page, 500)

    cocotb.start_soon(talk())
    assert await verdict(c) == ("spi", cs, sck, mosi, int(mode in (0, 3)))
    sent = [a for f in (*hello, page) for a, _ in f]
    assert await c.drain(1, len(sent), tries=4000) == sent
    await named(c, digit)
