# SPDX-License-Identifier: Apache-2.0

import cocotb

import onewire
from chip import fresh
from pulse import Line, us

ROM = onewire.rom(0x28, 0x0000B4C5D6E7)


async def setup(dut, temp=0x0191, **k):
    c = await fresh(dut)
    await c.frame(0xA, addr=2, words=[0x8C, 0])     # dallas crc
    line = Line(c)
    await c.run("ds18b20")
    await c.write(0, [ROM[i] | ROM[i + 1] << 8 for i in range(0, 8, 2)] + [temp])
    return c, line, onewire.Controller(line, **k)


@cocotb.test()
async def shortest_slots(dut):
    c, line, m = await setup(dut, one=1, zero=60, slot=61)
    assert await m.reset()
    await m.write([0x33])
    assert await m.read(8) == ROM
    assert await m.reset(low=640)
    await m.write([0x55] + ROM + [0xBE])
    assert await m.read(1) == [0x50]                # cut short by a reset
    await temperature(c, m)


@cocotb.test()
async def longest_slots(dut):
    c, line, m = await setup(dut, one=14, zero=120, slot=121)
    await temperature(c, m)


async def temperature(c, m):
    assert await m.reset()
    await m.write([0xCC, 0x44])
    assert await m.bit() == 1
    assert await m.reset()
    await m.write([0xCC, 0xBE])
    pad = await m.read(9)
    assert pad[:2] == [0x91, 0x01] and pad[8] == onewire.crc8(pad[:8])
    assert (await c.status())["late"] == 0


@cocotb.test()
async def write_limits(dut):
    c, line, m = await setup(dut, slot=65)
    assert await m.reset()
    await m.write([0xCC, 0x4E, 0x64, 0x9C, 0x3F])
    assert await m.reset()
    await m.write([0xCC, 0xBE])
    assert (await m.read(5))[2:] == [0x64, 0x9C, 0x3F]
    # somebody else's rom, so our chip stays quiet
    assert await m.reset()
    await m.write([0x55] + ROM[:7] + [ROM[7] ^ 1, 0xBE])
    assert await m.read(2) == [0xFF, 0xFF]


@cocotb.test()
async def found_by_search(dut):
    c, line, m = await setup(dut, slot=65)
    other = onewire.rom(0x28, 0x0000B4C5D6E5)
    cocotb.start_soon(onewire.Device(line, other).run())
    assert sorted(await m.search()) == sorted([ROM, other])
    await us(100)
    assert (await c.status())["late"] == 0
