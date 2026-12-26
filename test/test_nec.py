# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import collect, start_all, trace_uo, us


@cocotb.test()
async def both_ways(dut):
    """a sender and three receivers at once, each receiver with its own remote"""
    c = await fresh(dut)
    await start_all(c, "nec_tx", "nec_rx", ("nec_rx", {"ui0": "ui1", 1: 2}),
                    ("nec_rx", {"ui0": "ui2", 1: 3}))
    out = trace_uo(c, 0)

    async def fast_remote():
        # fast by 5 percent, with bursts made as long as a demodulator may
        await ir.play(lambda v: c.set_ui(0, v), ir.nec(0x5A, 0x0F), 0.95, ir.LONGEST)
        await us(3000)
        await ir.play(lambda v: c.set_ui(0, v), ir.NEC_REPEAT, 0.95, ir.LONGEST)

    async def slow_remote():
        # slow by 5 percent, with short bursts and a 16 bit address
        await ir.play(lambda v: c.set_ui(1, v), ir.nec(0xE1, 0x0104, True), 1.05, ir.SHORTEST)
        await us(3000)
        await ir.play(lambda v: c.set_ui(1, v), ir.NEC_REPEAT, 1.05, ir.SHORTEST)

    async def broken_remote():
        # cut short, then a repeat code
        await ir.play(lambda v: c.set_ui(2, v), ir.nec(0x5A, 0x0F)[:21])
        await us(3000)
        await ir.play(lambda v: c.set_ui(2, v), ir.NEC_REPEAT)

    jobs = [cocotb.start_soon(f()) for f in (fast_remote, slow_remote, broken_remote)]
    await c.push(0, [0x16, 0x04, 0x100])
    for j in jobs:
        await j
    await us(2000)
    assert await collect(c, 1, 3) == [0x5A, 0x0F, 0x100]
    assert await collect(c, 2, 3) == [0xE1, 0x0104, 0x100]
    assert await collect(c, 3, 1) == [0x100]
    assert await c.pull(3) == [None]
    marks = ir.bursts(out, 38)
    assert len(marks) == 34 + 2
    ir.check(ir.spans(marks[:34]), ir.nec(0x16, 0x04), 38)
    ir.check(ir.spans(marks[34:]), ir.NEC_REPEAT, 38)
    assert (await c.status())["late"] == 0
