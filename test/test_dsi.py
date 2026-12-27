# SPDX-License-Identifier: Apache-2.0
"""1200 baud manchester on a bus which is low when idle, one start bit, eight bits, four stop bits"""

import random

import cocotb

from chip import fresh
from pulse import collect, start_all, trace_uo, us

TE = 1e6 / 1200         # us, half a bit


def halves(level):
    """start bit is a 0, high bit goes first, a 0 is low then high and a 1 high then low"""
    bits = [0] + [level >> i & 1 for i in reversed(range(8))]
    return [v for b in bits for v in (b, 1 - b)]


async def play(c, values, te):
    for v in values:
        c.set_ui(0, v)
        await us(te)


def check(trace, levels, te):
    """each edge within 1 percent of half a bit, and four stop bits after each frame"""
    edges, end = trace.edges[1:], None
    for level in levels:
        want = halves(level) + [0]
        steps = [(i, b) for i, (a, b) in enumerate(zip([0] + want, want)) if a != b]
        got, edges = edges[:len(steps)], edges[len(steps):]
        assert [v for _, v in got] == [v for _, v in steps]
        start = got[0][0] - te              # first rise is half way through a start bit
        assert all(abs(t - start - i * te) < 0.01 * te for (t, _), (i, _) in zip(got, steps))
        assert end is None or start - end > 3.99 * te
        end = start + 18 * te
    assert not edges


@cocotb.test()
async def real_rate(dut):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await start_all(c, "dsi_ctrl", "dsi_gear")
    out = trace_uo(c, 0)
    await us(4000)
    await c.push(0, [0x5B])
    await play(c, halves(0xC4) + [0] * 4, 1.1 * TE)
    assert await collect(c, 1, 1) == [0xC4]
    assert await c.read(0) == [0xC4]
    check(out, [0x5B], TE)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def all_levels(dut):
    """20 times faster"""
    te = TE / 20
    r = random.Random(1)
    levels = [0x00, 0xFF, 0x55, 0xAA, r.randrange(256), r.randrange(256)]
    c = await fresh(dut)
    c.set_ui(0, 0)
    await start_all(c, "dsi_ctrl", "dsi_gear", TE=2500)
    out = trace_uo(c, 0)
    await us(4 * te)
    await c.push(0, levels)
    for i, v in enumerate(levels):
        await play(c, halves(v) + [0] * (4 - i % 3), te * (0.9 if i % 2 else 1.1))
        assert await c.read(0) == [v]
    assert await collect(c, 1, len(levels)) == levels
    good = halves(0x3C)
    for bad in (good[:9], good[:8] + [1, 1] + good[10:], good + [1, 1]):   # cut short, no edge, no stop bit
        await play(c, bad + [0] * 6, te)
        await play(c, good + [0] * 4, te)
        assert await collect(c, 1, 1) == [0x3C]
        assert await c.pull(1) == [None]
    check(out, levels, te)
    assert (await c.status())["late"] == 0
