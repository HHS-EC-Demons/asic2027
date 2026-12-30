# SPDX-License-Identifier: Apache-2.0

import cocotb

import i2c
import i2c_bus
from chip import fresh
from spikes import Spikes

START, STOP, READ, NACK = 0x100, 0x200, 0x400, 0x800
SPEED = {100: dict(HIGH=245, DELAY=110), 400: {}}


@cocotb.test()
@cocotb.parametrize(khz=[100, 400], stretch=[0, 7000])
async def i2c_controller(dut, khz, stretch):
    c = await fresh(dut)
    bus = i2c.Bus(c)
    mem = i2c.Memory(bus, 0x50, stretch)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    await c.run("i2c_ctrl", **SPEED[khz])
    # write 3 bytes at 0x10
    await c.push(0, [0xA0 | START, 0x10, 0xDE, 0xAD, 0x5A | STOP])
    assert await c.drain(1, 5) == [0, 0, 0, 0, 0]
    assert mem.mem[0x10:0x13] == [0xDE, 0xAD, 0x5A]
    # read back with a repeated start
    await c.push(0, [0xA0 | START, 0x11, 0xA1 | START, READ, READ | NACK | STOP])
    assert await c.drain(1, 5) == [0, 0, 0, 0xAD, 0x5A]
    # nobody home
    await c.push(0, [0x42 | START | STOP])
    assert await c.drain(1, 1) == [1]
    await c.cycles(2000)
    assert mem.stops == 3
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[100, 400])
async def controller_keeps_times(dut, khz):
    """every time of its standard, beside a memory whose bits come as late as this standard allows"""
    c, b, w = await i2c_bus.setup(dut, khz)
    m = i2c_bus.Memory(b, 0x50, delay=i2c_bus.LIMITS[khz][-1])
    cocotb.start_soon(m.run())
    await c.run("i2c_ctrl", **SPEED[khz])
    await c.push(0, [0xA0 | START, 0x10, 0xDE, 0xAD, 0x5A | STOP, 0xA0 | START, 0x10, 0xA1 | START, READ, READ, READ | NACK | STOP])
    assert await c.drain(1, 11) == [0] * 8 + [0xDE, 0xAD, 0x5A]
    await c.push(0, [0x42 | START | STOP, 0xA0 | START | STOP])
    assert await c.drain(1, 2) == [1, 0]
    await c.cycles(1000)
    assert w.log == [[(0xA0, 1), (0x10, 1), (0xDE, 1), (0xAD, 1), (0x5A, 1)], [(0xA0, 1), (0x10, 1)],
                     [(0xA1, 1), (0xDE, 1), (0xAD, 1), (0x5A, 0)], [(0x42, 0)], [(0xA0, 1)]]
    w.clean()
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[100, 400], spikes=[0, 1])
async def i2c_target(dut, khz, spikes):
    c = await fresh(dut)
    if spikes:
        Spikes(c, (2, 3), khz, gap=12000 // khz)
    bus = i2c.Bus(c)
    ctrl = i2c.Controller(bus, khz)
    cocotb.start_soon(bus.run())
    await c.run("i2c_regs")
    await c.write(0, list(range(0x20, 0x30)))
    await ctrl.start()
    assert await ctrl.write(0xA0)
    assert await ctrl.write(3)
    for b in (0x99, 0x88, 0x77):
        assert await ctrl.write(b)
    await ctrl.stop()
    assert await c.read(2, 5) == [0x22, 0x99, 0x88, 0x77, 0x26]
    await ctrl.start()
    assert await ctrl.write(0xA0)
    assert await ctrl.write(4)
    await ctrl.start()
    assert await ctrl.write(0xA1)
    assert [await ctrl.read(True), await ctrl.read(True), await ctrl.read(False)] == [0x88, 0x77, 0x26]
    await ctrl.stop()
    await ctrl.start()
    assert not await ctrl.write(0xA2)
    await ctrl.stop()
