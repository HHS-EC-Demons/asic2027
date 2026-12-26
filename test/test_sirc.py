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
    await start_all(c, "sirc_tx", "sirc_rx", ("sirc_rx", {"ui0": "ui1", 1: 2}))
    out = trace_uo(c, 0)

    async def remote(pin, rate, stretch):
        put = lambda v: c.set_ui(pin, v)
        await ir.play(put, ir.sirc(0x7F, 7), rate, stretch)     # not a length anyone sends
        await us(4000)
        for n, v in FRAMES:
            await ir.play(put, ir.sirc(v, n), rate, stretch)
            await us(4000)

    jobs = [cocotb.start_soon(remote(*j)) for j in ((0, 0.95, ir.LONGEST), (1, 1.05, ir.SHORTEST))]
    want = [w for f in FRAMES for w in words(*f)]
    await c.push(0, want)
    for j in jobs:
        await j
    for q in (1, 2):
        assert await collect(c, q, len(want)) == want
        assert await c.pull(q) == [None]
    assert (await c.status())["late"] == 0
    marks = ir.bursts(out, 40)
    for n, v in FRAMES:
        ir.check(ir.spans(marks[:n + 1]), ir.sirc(v, n), 40)
        marks = marks[n + 1:]
    assert not marks
