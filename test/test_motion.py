# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

from chip import fresh
from pulse import collect, trace_uo, us


class Encoder:
    """turns on ui0 and ui1, a leads b while position rises"""

    def __init__(self, c):
        self.c, self.at = c, 0
        self.show()

    def show(self):
        a, b = [(0, 0), (1, 0), (1, 1), (0, 1)][self.at % 4]
        self.c.set_ui(0, a)
        self.c.set_ui(1, b)

    async def turn(self, steps, period, wobble=0, rnd=random.Random(1)):
        """period is us for each edge, wobble a share of it that edges move by"""
        for _ in range(abs(steps)):
            self.at += 1 if steps > 0 else -1
            self.show()
            await us(period * (1 + rnd.uniform(-wobble, wobble)))


def signed(v):
    return v - 0x10000 if v & 0x8000 else v


@cocotb.test()
async def encoder(dut):
    c = await fresh(dut)
    e = Encoder(c)
    await c.run("quadrature")
    await c.write(0, [0, 0])
    for steps, period, wobble in ((41, 20, 0.3), (-100, 5, 0.3), (1000, 1, 0.3), (-2, 3, 0),
                                  (1, 1, 0), (-1, 1, 0), (1, 1, 0), (-900, 0.7, 0)):
        await e.turn(steps, period, wobble)
        await us(3)
        assert [signed(v) for v in await c.read(0, 2)] == [e.at, 0]
    # over 16 bits and back
    await c.write(0, [0x7FFE])
    await e.turn(5, 2)
    assert await c.read(0, 2) == [0x8003, 0]
    await c.write(0, [2])
    await e.turn(-5, 2)
    assert await c.read(0, 2) == [0xFFFD, 0]
    # both wires at once is a lost edge
    e.at += 2
    e.show()
    await us(3)
    assert await c.read(0, 2) == [0xFFFD, 1]


@cocotb.test()
async def stepper(dut):
    c = await fresh(dut)
    tick, start, top, ramp = 10, 512, 16384, 64
    await c.run("stepper", TICK=60 * tick, START=start, TOP=top, RAMP=ramp)
    step, way = trace_uo(c, 0), trace_uo(c, 1)
    moves = [250, -40, 3, -1]
    for n in moves:
        await c.push(0, [n & 0xFFFF])
        assert await collect(c, 1, 1) == [0]
    pulses = step.pulses(1)
    assert len(pulses) == sum(map(abs, moves))
    assert all(w >= 1.9 for _, w in pulses) and all(w >= 1.9 for _, w in step.pulses(0)[1:])
    for n in moves:
        mine, pulses = pulses[:abs(n)], pulses[abs(n):]
        level = [v for t, v in way.edges if t < mine[0][0] - 0.65][-1]
        assert level == (n < 0)
        assert not [t for t, _ in way.edges if mine[0][0] - 0.65 <= t <= mine[-1][0] + mine[-1][1]]
        profile([t for t, _ in mine], tick * 1e-6, start / 32768, top / 32768, ramp / 32768)
    assert (await c.status())["late"] == 0


def profile(times, tick, start, top, ramp):
    """constant acceleration to top speed, then same slope down, every step within one tick"""
    n = len(times)
    gaps = [(b - a) / (tick * 1e6) for a, b in zip(times, times[1:])]
    assert all(g > 1 / top - 1.01 for g in gaps), "faster than top speed"
    up = (top - start) / ramp                   # ticks to reach top speed
    reach = start * up + ramp * up * up / 2     # steps taken by then
    begin = times[0] / (tick * 1e6) - solve(1, start, ramp)
    for k, t in enumerate(times[:n // 2], 1):
        want = solve(k, start, ramp) if k <= reach else up + (k - reach) / top
        assert abs(t / (tick * 1e6) - begin - want) <= 1.6, f"step {k} of {n} is off its ramp"
    # slowing down mirrors speeding up
    if n > 20:
        half = n // 2
        a, b = times[half - 1] - begin * tick * 1e6, times[-1] - times[-half - 1]
        assert abs(a - b) < 0.12 * a, f"{a:.0f} us up but {b:.0f} down"


def solve(k, start, ramp):
    """ticks until position start*t + ramp*t*t/2 reaches k"""
    return ((start * start + 2 * ramp * k) ** 0.5 - start) / ramp
