# SPDX-License-Identifier: Apache-2.0
"""a clean line gives a net a wire's level some clocks after an edge, checked on every clock"""

import random

import cocotb
from cocotb.triggers import FallingEdge

from chip import asm, fresh

LATE = 4        # clocks more, from a pad to a net and from there to a pad
STILL = [4, 12]
SHOW = f"""
        clean net0, uio2, {STILL[0]}
        clean net1, uio3, {STILL[1]}
        spawn second
        wire in=net0 out=uo0
        jmp show
second: wire in=net1 out=uo1
show:   mov p, 1
        do 1 stream now {{ p: dcopy }}    # level of a net on every clock
        sync
"""
BUSY = """
again:  add x, 1
        jmp again
"""


def cleaned(levels, still):
    """what a net should hold on each clock"""
    out, level, left = [], levels[0], 0
    for was, v in zip([level] + levels, levels):
        if left:
            left -= 1
            if not left:
                level = v
        elif v != was:
            left = still
        out.append(level)
    return out


def wave(rnd, clocks, most):
    """levels on each clock, with pulses of every length alone, in bursts and beside edges"""
    out, v = [1] * 40, 1
    while len(out) < clocks:
        for _ in range(rnd.randint(1, 6)):
            v ^= 1
            out += [v] * rnd.randint(1, rnd.choice([2, most, 3 * most]))
        out += [v] * rnd.randint(1, 6 * most)
    return out[:clocks] + [out[clocks - 1]] * 60


@cocotb.test()
@cocotb.parametrize(others=[0, 9], seed=[1, 2])
async def every_clock(dut, others, seed):
    c, rnd = await fresh(dut), random.Random(seed)
    await c.load(asm.assemble(SHOW, "show"))
    await c.load(asm.assemble(BUSY, "busy"), at=100)
    await c.go(0)
    for _ in range(others):
        await c.go(100)
    sent = [wave(rnd, 40000, most) for most in STILL]
    seen = [[], []]
    for levels in zip(*sent):
        await FallingEdge(dut.clk)
        for i, v in enumerate(levels):
            seen[i].append(c.uo(i))
            c.set_uio(2 + i, v)
    for i, still in enumerate(STILL):
        edges = [sum(a != b for a, b in zip(x, x[1:])) for x in (sent[i], seen[i])]
        dut._log.info(f"CLEAN {still} clocks, {edges[0]} edges in and {edges[1]} out")
        assert edges[0] > 2 * edges[1] > 1000
        assert seen[i][LATE:] == cleaned(sent[i], still)[:-LATE]


@cocotb.test()
@cocotb.parametrize(still=[1, 4, 60])
async def one_pulse(dut, still):
    """a pulse no longer than this stays out, one clock more and it passes"""
    c = await fresh(dut)
    await c.load(asm.assemble(SHOW.replace(f"uio2, {STILL[0]}", f"uio2, {still}"), "show"))
    await c.go(0)
    for long in (1, still, still + 1):
        low = 0
        for i in range(still * 3 + 20):
            await FallingEdge(dut.clk)
            low += not c.uo(0)
            c.set_uio(2, int(i >= long))
        dut._log.info(f"CLEAN {still} clocks, a pulse of {long} gives {low}")
        assert (low > 0) == (long > still)
