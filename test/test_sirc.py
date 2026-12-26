# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import collect, start_all, trace_uo, us

FRAMES = [(12, 0x0B5), (20, 0xC1234), (15, 0x7F80)]


def words(n, v):
    return [n, v & 0xFFFF] + ([v >> 16] if n > 16 else [])


@cocotb.test()
async def both_ways(dut):
    c = await fresh(dut)
    await start_all(c, "sirc_tx", ("sirc_tx", {"net0": "net1", "uo0": "uo1", 0: 5}), "sirc_rx",
                    ("sirc_rx", {"ui0": "ui1", 1: 2}), ("sirc_rx", {"ui0": "ui2", 1: 3}))
    outs = trace_uo(c, 0), trace_uo(c, 1)

    async def remote(pin, rate, stretch, *frames):
        for n, v in frames:
            await ir.play(lambda v: c.set_ui(pin, v), ir.sirc(v, n), rate, stretch)
            await us(4000)

    # 7 bits is not a length anyone sends
    short, long, mid = FRAMES
    jobs = [cocotb.start_soon(remote(*j)) for j in (
        (0, 0.95, ir.LONGEST, (7, 0x7F), short), (1, 1.05, ir.SHORTEST, long),
        (2, 1.05, ir.LONGEST, mid))]
    await c.push(0, words(*short) + words(*mid))
    await c.push(5, words(*long))
    for j in jobs:
        await j
    await us(32000)
    for q, f in ((1, short), (2, long), (3, mid)):
        want = words(*f)
        assert await collect(c, q, len(want)) == want
        assert await c.pull(q) == [None]
    assert (await c.status())["late"] == 0
    marks = ir.bursts(outs[0], 40)
    ir.check(ir.spans(marks[:13]), ir.sirc(short[1], 12), 40)
    ir.check(ir.spans(marks[13:]), ir.sirc(mid[1], 15), 40)
    assert abs(marks[13][0] - marks[0][0] - 45000) < 50, "frames start 45 ms apart"
    ir.check(ir.spans(ir.bursts(outs[1], 40)), ir.sirc(long[1], 20), 40)
