# SPDX-License-Identifier: Apache-2.0
"""unknown devices on uio0 to uio3, chip must name protocol, wires and rate and miss nothing"""

import cocotb
from cocotb.triggers import Timer

import i2c
import uart
from chip import fresh

RATES = [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600]


def others(a):
    return [b for b in range(4) if b != a]


def name(rnd, guess):
    """what a round and guess number stand for"""
    if rnd == 0:
        scl = guess // 3
        return ("i2c", scl, others(scl)[guess % 3])
    if rnd < 5:
        cs, i = guess // 3, guess % 3
        return ("spi", cs, others(cs)[(i + 1) % 3], others(cs)[(i + (0 if rnd < 3 else 2)) % 3], rnd % 2)
    rate = (rnd - 5) % 3 * 3 + (guess >> 2)
    return ("uart", guess & 3, RATES[rate], rnd >= 8)


async def verdict(c):
    return name(*await c.drain(1, 2, tries=4000))


@cocotb.test()
@cocotb.parametrize(case=[(0, 115200, 0), (3, 921600, 0), (2, 38400, 1), (1, 9600, 0), (1, 460800, 1)])
async def finds_uart(dut, case):
    wire, baud, flip = case
    c = await fresh(dut)
    c.set_uio(wire, 1 ^ flip)
    await c.run("identify")
    data = [(i * 73 + 41) & 255 for i in range(30)]
    await uart.send(lambda v: c.set_uio(wire, v ^ flip), data, baud)
    assert await verdict(c) == ("uart", wire, baud, bool(flip))
    assert await c.drain(1, len(data)) == data
    assert (await c.tape())["lost"] == 0


@cocotb.test()
@cocotb.parametrize(case=[(12, 3, 921600), (14, 0, 115200)])
async def finds_late(dut, case):
    """a sender may stay silent for longer than all rounds take, and still loses no byte"""
    rest, wire, baud = case
    c = await fresh(dut)
    await c.run("identify")
    await Timer(rest, "ms")
    data = [(i * 73 + 41) & 255 for i in range(20)]
    await uart.send(lambda v: c.set_uio(wire, v), data, baud)
    assert await verdict(c) == ("uart", wire, baud, False)
    assert await c.drain(1, len(data)) == data
    assert (await c.tape())["lost"] == 0


DULL = [b"hihihihihihihi", b"aaaaaaaaaaaaaa", b"00000000000000", b"AT\r\nAT\r\nAT\r\n", b"U" * 32]


async def dull(dut, text, baud, flip):
    """repeated letters fit other rates and levels as well, and only one answer is right"""
    c = await fresh(dut)
    c.set_uio(1, 1 ^ flip)
    await c.run("identify")
    await uart.send(lambda v: c.set_uio(1, v ^ flip), list(text), baud)
    assert await verdict(c) == ("uart", 1, baud, bool(flip))
    assert await c.drain(1, len(text)) == list(text)


async def spi_frame(c, cs, sck, mosi, miso, mode, data, half):
    """data changes on one clock edge and is read on its other one"""
    cpol, cpha = mode >> 1, mode & 1
    c.set_uio(cs, 0)
    await Timer(half, "ns")
    for a, b in data:
        for i in reversed(range(8)):
            if cpha:
                c.set_uio(sck, 1 - cpol)
            c.set_uio(mosi, (a >> i) & 1)
            c.set_uio(miso, (b >> i) & 1)
            await Timer(half, "ns")
            c.set_uio(sck, cpol if cpha else 1 - cpol)
            await Timer(half, "ns")
            if not cpha:
                c.set_uio(sck, cpol)
    await Timer(half, "ns")
    c.set_uio(cs, 1)
    await Timer(half * 4, "ns")


@cocotb.test()
@cocotb.parametrize(case=[(0, 1, 2, 3, 0, 500), (3, 0, 1, 2, 1, 250), (1, 2, 3, 0, 2, 1000),
                          (2, 3, 0, 1, 3, 100)])
async def finds_spi(dut, case):
    cs, sck, mosi, miso, mode, half = case
    c = await fresh(dut)
    c.set_uio(sck, mode >> 1)
    await c.run("identify")
    data = [(0x9F, 0xFF), (0x12, 0x00), (0x34, 0xEF)], [(0x03, 0xFF), (0x56, 0xFF)], [(0x6B, 0xFF)], [
        (0x05, 0xFF), (0x00, 0x02)]
    for f in data:
        await spi_frame(c, cs, sck, mosi, miso, mode, f, half)
    got = await verdict(c)
    assert got == ("spi", cs, sck, mosi, int(mode in (0, 3)))
    sent = [a for f in data for a, _ in f]
    assert await c.drain(1, len(sent)) == sent
    assert (await c.tape())["lost"] == 0


@cocotb.test()
@cocotb.parametrize(case=[(0, 1, 100), (3, 1, 400), (2, 3, 100), (1, 0, 400)])
async def finds_i2c(dut, case):
    scl, sda, khz = case
    c = await fresh(dut)
    bus = i2c.Bus(c, scl, sda)
    mem = i2c.Memory(bus, 0x50)
    ctrl = i2c.Controller(bus, khz)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    await c.run("identify")
    await ctrl.start()
    for b in (0xA0, 0x10, 0xC3):
        assert await ctrl.write(b)
    await ctrl.stop()
    await ctrl.start()
    for b in (0xA0, 0x10):
        assert await ctrl.write(b)
    await ctrl.start()
    assert await ctrl.write(0xA1)
    assert await ctrl.read(True) == 0xC3
    assert await ctrl.read(False) == mem.mem[0x11]
    await ctrl.stop()
    assert await verdict(c) == ("i2c", scl, sda)
    first = 0x200
    want = [first | 0xA0 << 1, 0x10 << 1, 0xC3 << 1, first | 0xA0 << 1, 0x10 << 1, first | 0xA1 << 1,
            0xC3 << 1, mem.mem[0x11] << 1 | 1]
    assert await c.drain(1, len(want)) == want
    assert (await c.tape())["lost"] == 0
