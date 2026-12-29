# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import i2c_bus
from i2c_bus import SCL, SDA, setup
from spikes import Spikes


@cocotb.test()
@cocotb.parametrize(khz=[100, 400, 1000], spikes=[0, 1])
async def eeprom(dut, khz, spikes=0):
    c, b, w = await setup(dut, khz, target=True)
    if spikes:
        Spikes(c, (SCL, SDA), khz, gap=max(17, 12000 // khz))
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

    # a stop right after an address starts no write, whatever our memory held before
    assert await ctrl.send(0x50, [0xFD]) == 2
    assert await ctrl.fetch(0x50, 2) == data[0xFD:0xFF]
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
@cocotb.parametrize(khz=[100, 400, 1000], spikes=[0, 1])
async def twelve_ports(dut, khz, spikes):
    c, b, w = await setup(dut, khz, target=True)
    if spikes:
        Spikes(c, (SCL, SDA), khz, gap=max(17, 12000 // khz))
    ctrl = i2c_bus.Controller(b, khz)
    await c.run("i2c_ports")
    rnd = random.Random(khz)
    port = [0] * 12
    order = list(range(12))
    rnd.shuffle(order)
    for n in order:
        port[n] = rnd.getrandbits(8)
        assert await ctrl.send(0x20 + n, [port[n]]) == 2
    for n in rnd.sample(order, 6):
        assert await ctrl.fetch(0x20 + n, 2) == [port[n]] * 2
    for absent in (0x1F, 0x2C, 0x60, 0x7F):
        assert await ctrl.send(absent, [0]) == 0
    # one transfer that visits three ports with new starts
    assert await ctrl.send(0x23, [1, 2, 3], stop=False) == 4
    await ctrl.again()
    for v in (0x2A << 1, 0x99):
        assert await ctrl.write(v)
    assert await ctrl.fetch(0x2B, 1, again=True) == [port[11]]
    port[3], port[10] = 3, 0x99
    assert await c.read(0, 12) == port
    # bytes for another device match no port
    assert await ctrl.send(0x55, [0x46, 0x46]) == 0
    await Timer(5, "us")
    assert await ctrl.fetch(0x23, 1) == [3]
    w.clean()
