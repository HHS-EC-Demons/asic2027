# SPDX-License-Identifier: Apache-2.0

import cocotb

import i2c
from chip import fresh
from spikes import Spikes

START, STOP, READ, NACK = 0x100, 0x200, 0x400, 0x800


@cocotb.test()
@cocotb.parametrize(khz=[100, 400], stretch=[0, 7000])
async def i2c_controller(dut, khz, stretch):
    c = await fresh(dut)
    bus = i2c.Bus(c)
    mem = i2c.Memory(bus, 0x50, stretch)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    low, step = (200, 200) if khz == 100 else (90, 30)
    await c.run("i2c_ctrl", LOW=low, STEP=step)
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
