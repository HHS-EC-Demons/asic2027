# SPDX-License-Identifier: Apache-2.0
"""frames a dali control gear must leave alone, or give to its host"""

import cocotb

import dali
from chip import fresh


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
