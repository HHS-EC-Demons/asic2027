# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import collect, start_all, us


@cocotb.test()
async def receivers(dut):
    """four receivers at once, each with its own remote"""
    c = await fresh(dut)
    await start_all(c, "nec_rx", *[("nec_rx", {"ui0": f"ui{i}", 1: i + 1}) for i in (1, 2, 3)])

    async def remote(pin, *frames):
        for times, rate, stretch in frames:
            await ir.play(lambda v: c.set_ui(pin, v), times, rate, stretch)
            await us(3000)

    jobs = [cocotb.start_soon(remote(*r)) for r in (
        # 5 percent fast or slow, with bursts as long or as short as a demodulator may make them
        (0, (ir.nec(0x5A, 0x0F), 0.95, ir.LONGEST)),
        (1, (ir.nec(0xE1, 0x0100, True), 1.05, ir.SHORTEST)),
        (2, (ir.nec(0x5A, 0x0F)[:21], 1, 0), (ir.NEC_REPEAT, 1, 0)),        # cut short
        (3, (ir.NEC_REPEAT, 0.95, ir.LONGEST), (ir.NEC_REPEAT, 1.05, ir.SHORTEST)))]
    for j in jobs:
        await j
    for q, want in ((1, [0x5A, 0x0F]), (2, [0xE1, 0x0100]), (3, [0x100]), (4, [0x100, 0x100])):
        assert await collect(c, q, len(want)) == want
        assert await c.pull(q) == [None]
    assert (await c.status())["late"] == 0
