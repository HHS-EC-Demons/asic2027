# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import collect, start_all, trace_uo, us

RC5 = [0x1175, 0x0AAA]              # second one is a command from 64 up
RC6 = [(0x0, 0x04A5), (0x1, 0xFF00)]


@cocotb.test()
async def rc5_and_rc6(dut):
    """both protocols both ways at once, receivers hear remotes at each end of their limits"""
    c = await fresh(dut)
    await start_all(c, "rc5_tx", ("rc5_rx", {}), ("rc5_rx", {"ui0": "ui1", 1: 2}),
                    ("rc6_tx", {"net0": "net1", "uo0": "uo1", 0: 3}),
                    ("rc6_rx", {"ui0": "ui2", 1: 4}), ("rc6_rx", {"ui0": "ui3", 1: 5}))
    five, six = trace_uo(c, 0), trace_uo(c, 1)

    async def remote(pin, frame, rate, stretch):
        put = lambda v: c.set_ui(pin, v)
        await ir.play(put, frame[:7], rate, stretch)            # cut short
        await us(5000)
        await ir.play(put, frame, rate, stretch)
        await us(4000)

    a, b = [ir.rc5(w) for w in RC5], [ir.rc6(*w) for w in RC6]
    jobs = [cocotb.start_soon(remote(*j)) for j in (
        (0, a[0], 0.98, ir.LONGEST), (1, a[1], 1.02, ir.SHORTEST),
        (2, b[0], 0.98, ir.LONGEST), (3, b[1], 1.02, ir.SHORTEST))]
    await c.push(0, RC5)
    await c.push(3, [w for pair in RC6 for w in pair])
    for j in jobs:
        await j
    for q, want in ((1, RC5[:1]), (2, RC5[1:]), (4, [*RC6[0]]), (5, [*RC6[1]])):
        assert await collect(c, q, len(want)) == want
        assert await c.pull(q) == [None]
    await us(10000)
    assert (await c.status())["late"] == 0
    split(five, a)
    split(six, b)


def split(trace, frames):
    marks = ir.bursts(trace, 36)
    for f in frames:
        n = (len(f) + 1) // 2
        ir.check(ir.spans(marks[:n]), f, 36)
        marks = marks[n:]
    assert not marks
