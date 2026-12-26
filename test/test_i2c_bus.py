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


async def setup(dut, khz, target=False):
    c = await fresh(dut)
    b = Board(c)
    w = i2c_bus.Watcher(b, khz, target)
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


@cocotb.test()
@cocotb.parametrize(khz=[100, 400, 1000])
async def two_controllers(dut, khz):
    c, b, w = await setup(dut, khz)
    parts = {a: i2c_bus.Memory(b, a) for a in (0x10, 0x20, 0x50, 0x60)}
    for m in parts.values():
        cocotb.start_soon(m.run())
    rival = i2c_bus.Controller(b, khz, "rival")
    await c.run("i2c_multi", **SPEED[khz])
    lost = 0
    # address and data of chip, then of its rival, and where rival should lose
    for mine, data, theirs, reply, at in [
        (0x50, [1, 0xAA], 0x20, [2, 0x77], None),       # chip loses in its address
        (0x10, [3, 0x55], 0x60, [4, 0x66], 0),          # chip wins
        (0x60, [5, 0xF0], 0x60, [5, 0x70], None),       # chip loses in its last byte
        (0x60, [6, 0x0F], 0x60, [7, 0x0F], 1),          # chip wins in its second byte
    ]:
        run = cocotb.start_soon(rival.compete([theirs << 1] + reply))
        await c.push(0, [mine, 2] + data)
        assert await c.drain(1, 1) == [0]
        assert await run == at
        assert parts[mine].mem[data[0]] == data[1]
        if at is None:
            lost += 1
            assert parts[theirs].mem[reply[0]] == (reply[1] if data[0] != reply[0] else data[1])
        assert await c.read(LOST) == [lost]
    sent = [t for t in w.log if len(t) == 3 and t[0][1]]
    assert [(0xC0, 1), (5, 1), (0x70, 1)] in sent and [(0xC0, 1), (5, 1), (0xF0, 1)] in sent
    # chip holds off while a rival owns this bus
    run = cocotb.start_soon(rival.send(0x20, list(range(16, 28))))
    await b.fall(i2c_bus.SCL)
    await c.push(0, [0x10, 2, 9, 0x99])
    assert await run == 13
    assert await c.drain(1, 1) == [0]
    assert await c.read(LOST) == [lost]
    assert parts[0x10].mem[9] == 0x99 and parts[0x20].mem[16:27] == list(range(17, 28))
    w.clean()


@cocotb.test()
@cocotb.parametrize(khz=[100, 400, 1000])
async def eeprom(dut, khz):
    c, b, w = await setup(dut, khz, target=True)
    rnd = random.Random(khz)
    data = [rnd.getrandbits(8) for _ in range(256)]
    await c.write(256, data)
    ctrl = i2c_bus.Controller(b, khz)
    await c.run("i2c_eeprom", BUSY=1)

    async def read(at, n):
        assert await ctrl.send(0x50, [at], stop=False) == 2
        return await ctrl.fetch(0x50, n, again=True)

    async def poll():
        tries = 0
        while await ctrl.send(0x50, []) == 0:
            tries += 1
        return tries

    assert await read(0xFD, 5) == data[0xFD:] + data[:2]
    # reads go on from where last one ended
    assert await ctrl.fetch(0x50, 2) == data[2:4]
    assert await ctrl.send(0x51, [0]) == 0
    # ten bytes into a page of eight wrap, so first two are replaced
    new = [rnd.getrandbits(8) for _ in range(10)]
    assert await ctrl.send(0x50, [0x35] + new) == 12
    assert await poll() > 3
    for i, v in enumerate(new):
        data[0x30 | (0x35 + i) & 7] = v
    assert await read(0x2F, 10) == data[0x2F:0x39]
    # a new start in place of a stop drops bytes
    assert await ctrl.send(0x50, [0x80, 1, 2], stop=False) == 4
    assert await ctrl.fetch(0x50, 1, again=True) is not None
    assert await read(0x80, 2) == data[0x80:0x82]
    assert await ctrl.send(0x50, [0xFF, 0x5C]) == 3
    assert await poll() > 3
    data[0xFF] = 0x5C
    assert await c.read(256, 256) == data
    w.clean()
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[100, 400, 1000])
async def sixteen_ports(dut, khz):
    c, b, w = await setup(dut, khz, target=True)
    ctrl = i2c_bus.Controller(b, khz)
    await c.run("i2c_ports")
    rnd = random.Random(khz)
    port = [0] * 16
    order = list(range(16))
    rnd.shuffle(order)
    for n in order:
        port[n] = rnd.getrandbits(8)
        assert await ctrl.send(0x20 + n, [port[n]]) == 2
    for n in rnd.sample(order, 6):
        assert await ctrl.fetch(0x20 + n, 2) == [port[n]] * 2
    for absent in (0x1F, 0x30, 0x60, 0x7F):
        assert await ctrl.send(absent, [0]) == 0
    # one transfer that visits three ports with new starts
    assert await ctrl.send(0x23, [1, 2, 3], stop=False) == 4
    await ctrl.again()
    for v in (0x2B << 1, 0x99):
        assert await ctrl.write(v)
    assert await ctrl.fetch(0x2C, 1, again=True) == [port[12]]
    port[3], port[11] = 3, 0x99
    assert await c.read(0, 16) == port
    # bytes for another device match no port
    assert await ctrl.send(0x55, [0x46, 0x46]) == 0
    await Timer(5, "us")
    assert await ctrl.fetch(0x23, 1) == [3]
    w.clean()
