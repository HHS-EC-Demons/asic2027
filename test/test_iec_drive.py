# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh, program
from iec import FAST, SLOW, Controller
from pulse import collect, us


async def setup(dut, times):
    c = await fresh(dut)
    prog = program("iec")
    await c.load(prog)
    await c.go(prog.labels["drive"])
    return c, Controller(c, times)


@cocotb.test()
@cocotb.parametrize(n=[3, 1])
async def drive(dut, n):
    """an outside controller saves to our chip, then loads from it"""
    c, ctrl = await setup(dut, FAST if n == 3 else SLOW)
    data = [0x00, 0xFF, 0xA6][-n:]
    await ctrl.attention(0x28, 0xF2)
    await ctrl.data_phase(data)
    await ctrl.attention(0x3F)
    await ctrl.release()
    assert await collect(c, 1, 2 + n) == [0x128, 0x1F2] + data[:-1] + [0x2A6]
    await c.push(0, data[:-1] + [0x2A6])
    await ctrl.attention(0x48, 0x62)
    assert await ctrl.read() == data
    await ctrl.attention(0x5F)
    await ctrl.release()
    assert await collect(c, 1, 2) == [0x148, 0x162]
    assert await c.pull(1) == [None]
    assert ctrl.clk.level and ctrl.data.level
    assert (await c.status())["late"] == 0


@cocotb.test()
async def interrupted(dut):
    """a call for someone else, then attention in midst of a byte"""
    c, ctrl = await setup(dut, FAST)
    await ctrl.attention(0x29)
    await us(100)
    assert ctrl.data.level, "device 9 is not here"
    await ctrl.release()
    await ctrl.attention(0x28, 0x62)
    ctrl.atn.pull("ctrl", False)
    await ctrl.say(0x55)
    await ctrl.say(0xAA, bits=3)
    await ctrl.attention(0x3F, 0x28, 0x63)
    await ctrl.data_phase([0x81])
    await ctrl.attention(0x3F)
    await ctrl.release()
    want = [0x128, 0x162, 0x55, 0x128, 0x163, 0x281]
    assert await collect(c, 1, len(want)) == want
    assert await c.pull(1) == [None]
    assert ctrl.clk.level and ctrl.data.level
    assert (await c.status())["late"] == 0
