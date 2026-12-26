# SPDX-License-Identifier: Apache-2.0
"""chip as dali controller"""

import cocotb

import dali
from chip import fresh


@cocotb.test()
async def asks_a_gear(dut):
    c = await fresh(dut)
    bus = dali.Bus(c, dut, -0.1)
    await c.run("dali_ctrl")
    await c.push(0, [0x0BA0, 0xFE80])
    v, _, _ = await bus.receive(16, 5)
    assert v == 0x0BA0
    await bus.half(1, 7)                # answer after 7 half bits at least
    await bus.send(0xB2, 8)
    quiet = bus.line.times[-1] + 4 * bus.te
    assert await c.drain(1, 1, 5000) == [0xB2]
    while bus.own.after(quiet, 0) is None:
        await bus.half(1)
    assert bus.own.after(quiet, 0) - quiet > 22 * dali.TE
    assert (await c.status())["late"] == 0
