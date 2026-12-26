# SPDX-License-Identifier: Apache-2.0
"""chip as dali control gear"""

import cocotb

import dali
from chip import fresh


@cocotb.test()
async def obeys_and_answers(dut):
    c = await fresh(dut)
    bus = dali.Bus(c, dut, 0.1)
    await c.run("dali_gear")
    await bus.half(1, 6)
    await bus.send(0x0A7B, 16)          # level 123 for address 5
    assert await c.read(0) == [123]
    await bus.half(1, 4)
    bus.te = dali.TE / 0.9
    await bus.send(0x0BA0, 16)          # ask for that level
    end = bus.line.times[-1] + 4 * bus.te
    v, start, _ = await bus.receive(8, 12)
    assert v == 123
    assert 2.92 <= (start - end) / 1e9 <= 9.17
    assert (await c.status())["late"] == 0


@cocotb.test()
async def ignores_others(dut):
    c = await fresh(dut)
    bus = dali.Bus(c, dut)
    await c.run("dali_gear")
    await bus.send(0x0C10, 16)          # address 6
    await bus.half(1, 4)
    await bus.send(0x0A, 7)             # cut short
    await bus.half(1, 4)
    await bus.send(0xFF20, 16)          # broadcast command for host
    assert await c.read(0) == [254]
    assert await c.pull(1, 2) == [0xFF20, None]
