# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import collect, start_all, trace_uo, us


async def both_ways(dut, name, put, frames, words, **defs):
    """a sender and two receivers at once, receivers hear remotes at each end of their limits"""
    c = await fresh(dut)
    await start_all(c, name + "_tx", name + "_rx", (name + "_rx", {"ui0": "ui1", 1: 2}), **defs)
    out = trace_uo(c, 0)

    async def remote(pin, frame, rate, stretch):
        level = lambda v: c.set_ui(pin, v)
        await ir.play(level, frame[:7], rate, stretch)          # cut short
        await us(5000)
        await ir.play(level, frame, rate, stretch)
        await us(4000)

    jobs = [cocotb.start_soon(remote(0, frames[0], 0.98, ir.LONGEST)),
            cocotb.start_soon(remote(1, frames[1], 1.02, ir.SHORTEST))]
    await c.push(0, put)
    for j in jobs:
        await j
    for q in (1, 2):
        assert await collect(c, q, len(words[0])) == words[q - 1]
        assert await c.pull(q) == [None]
    await us(21000)                         # senders need up to 57 ms for both
    assert (await c.status())["late"] == 0
    marks, starts = ir.bursts(out, 36), []
    for f in frames:
        n = (len(f) + 1) // 2
        ir.check(ir.spans(marks[:n]), f, 36)
        starts.append(marks[0][0])
        marks = marks[n:]
    assert not marks
    return starts[1] - starts[0]


@cocotb.test()
async def rc5(dut):
    words = [0x1175, 0x0AAA]                # second one is a command from 64 up
    # a short rest saves time here, 99 halves outside tests
    apart = await both_ways(dut, "rc5", words, [ir.rc5(w) for w in words], [[w] for w in words], REST=4)
    assert abs(apart - (2 * 14 + 1 + 4) * 889) < 60
