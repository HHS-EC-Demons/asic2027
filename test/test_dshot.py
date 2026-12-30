# SPDX-License-Identifier: Apache-2.0
"""DShot between a flight controller and motor drivers, with each partner written from public descriptions"""

import random

import cocotb

from chip import MHZ, fresh
from pulse import trace_uo, us

RATES = 150, 300, 600, 1200     # kbit/s
HIGHS = 0.375, 0.75             # parts of a bit a 0 and a 1 stay high


def word(value, check=0):
    """12 bits and their check, which is all three nibbles XORed, or its inverse if check is 15"""
    return value << 4 | (value ^ value >> 4 ^ value >> 8 ^ check) & 15


def read(widths, bit):
    """bits a motor driver gets from pulses of these lengths"""
    bits = 0
    for w in widths:
        fits = [b for b, high in enumerate(HIGHS) if abs(w / bit - high) < 0.03]
        assert len(fits) == 1, f"a pulse of {w / bit:.3f} bits"
        bits = bits << 1 | fits[0]
    return bits


@cocotb.test()
@cocotb.parametrize(rate=RATES)
async def sender(dut, rate):
    c = await fresh(dut)
    await c.run("dshot_tx", BIT=MHZ * 1000 // rate)
    out, r, bit = trace_uo(c, 0), random.Random(rate), 1000 / rate
    values = [0, 0xFFF, 1046 << 1] + [r.randrange(4096) for _ in range(7)]
    await c.push(0, values)
    await us(20 * bit * len(values))
    pulses = out.pulses(1)
    assert len(pulses) == 16 * len(values)
    for i, value in enumerate(values):
        frame = pulses[16 * i:16 * i + 17]
        starts = [t for t, _ in frame]
        steps = [(b - a) / bit for a, b in zip(starts, starts[1:])]
        assert all(abs(s - 1) < 0.01 for s in steps[:15]) and min(steps[15:], default=9) > 3
        for clock in 0.99, 1.01:
            assert read([w for _, w in frame[:16]], bit * clock) == word(value)
    assert word(1046 << 1) == 0b1000001011000110        # an example of brushlesswhoop.com
    assert (await c.status())["late"] == 0
