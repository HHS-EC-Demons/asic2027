# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import i2c_bus
from board import Board
from chip import fresh

SPEED = {100: dict(HIGH=245, DELAY=110), 400: dict(HIGH=50, DELAY=50), 1000: dict(HIGH=19, DELAY=19)}
TEN, PEC = 0x400, 0x800
LOST = 6


async def setup(dut, khz, *devices):
    c = await fresh(dut)
    b = Board(c)
    w = i2c_bus.Watcher(b, khz)
    cocotb.start_soon(b.run())
    cocotb.start_soon(w.run())
    await c.frame(0xA, addr=2, words=[0x00E0, 0])
    return c, b, w


@cocotb.test()
@cocotb.parametrize(khz=[100, 400, 1000])
async def ten_bit_address(dut, khz):
    c, b, w = await setup(dut, khz)
    m = i2c_bus.Memory(b, 0x2A5, ten=True)
    other = i2c_bus.Memory(b, 0x1A5, ten=True)
    cocotb.start_soon(m.run())
    cocotb.start_soon(other.run())
    await c.run("i2c_multi", **SPEED[khz])
    await c.push(0, [0x2A5 | TEN, 3, 0x40, 0x11, 0xEE])
    assert await c.drain(1, 1) == [0]
    assert m.mem[0x40:0x42] == [0x11, 0xEE]
    await c.push(0, [0x2A5 | TEN, 1 | 3 << 8, 0x3F])
    assert await c.drain(1, 4) == [0, m.mem[0x3F], 0x11, 0xEE]
    await c.push(0, [0x2A4 | TEN, 1, 0])
    assert await c.drain(1, 1) == [1]
    # a read needs its address written first, even with no bytes to write
    await c.push(0, [0x1A5 | TEN, 2 << 8])
    assert await c.drain(1, 3) == [0, other.mem[0], other.mem[1]]
    assert w.log[1] == [(0xF4, 1), (0xA5, 1), (0x3F, 1)]
    assert w.log[2][0] == (0xF5, 1)
    w.clean()
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[100, 400])
async def packet_error_check(dut, khz):
    c, b, w = await setup(dut, khz)
    m = i2c_bus.Memory(b, 0x2C, pec=True, stretch=3000)
    cocotb.start_soon(m.run())
    await c.run("i2c_multi", **SPEED[khz])
    await c.push(0, [0x2C | PEC, 3, 0x10, 0xBE, 0xEF])
    assert await c.drain(1, 1) == [0]
    assert m.mem[0x10:0x12] == [0xBE, 0xEF] and m.bad == 0
    assert w.log[0][-1] == (i2c_bus.crc8([0x58, 0x10, 0xBE, 0xEF]), 1)
    await c.push(0, [0x2C | PEC, 1 | 2 << 8, 0x10])
    assert await c.drain(1, 3) == [0, 0xBE, 0xEF]
    m.spoil = 0x20
    await c.push(0, [0x2C | PEC, 1 | 2 << 8, 0x10])
    assert await c.drain(1, 1) == [2]
    # without a check byte this target drops a write
    await c.push(0, [0x2C, 3, 0x10, 0x01, 0x02, 0x2D, 0])
    assert await c.drain(1, 2) == [0, 1]
    assert m.bad == 1 and m.mem[0x10] == 0xBE
    m.spoil = 0
    await c.push(0, [0x2C | PEC, 1 | 2 << 8, 0x11])
    assert await c.drain(1, 3) == [0, 0xEF, m.mem[0x12]]
    w.clean()
    assert (await c.status())["late"] == 0
