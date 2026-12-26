# SPDX-License-Identifier: Apache-2.0
"""a delay stays right however long a thread was busy before it"""

import cocotb
from cocotb.triggers import ValueChange, with_timeout
from cocotb.utils import get_sim_time

from chip import CLK_PS, asm, fresh

BUSY = """
        wire out=uo0
        mov p, 1000
        mov z, LOOPS
        do 1 { now: d0 }
spin:   dec z, spin             # 3 clocks
        do 1 { p: d1 }
        halt
"""


async def level(dut, v):
    while (int(dut.uo_out.value) & 1) != v:
        await ValueChange(dut.uo_out)
    return get_sim_time("ns")


async def pulse(dut):
    start = await level(dut, 0)  # outputs idle high
    return await level(dut, 1) - start


@cocotb.test()
@cocotb.parametrize(loops=[100, 21845, 22100, 30000, 43650, 60000])
async def overdue_event_fires_at_once(dut, loops):
    """timers hold 17 bits, so a wait past 65536 clocks must not look like a future one"""
    c = await fresh(dut)
    await c.load(asm.assemble(BUSY, "busy", {"LOOPS": loops}))
    task = cocotb.start_soon(pulse(dut))
    await c.go()
    clocks = round(await with_timeout(task, 6, "ms") * 1000 / CLK_PS)
    if loops == 100:
        assert clocks == 1000
    else:
        assert 3 * loops <= clocks <= 3 * loops + 40, f"{clocks - 3 * loops} clocks late"
    assert bool((await c.status())["late"]) == (loops != 100)
