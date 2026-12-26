# SPDX-License-Identifier: Apache-2.0
"""outside arinc 429 equipment, written from its part 1, all timing in ps"""

import random

from cocotb.triggers import Timer
from cocotb.utils import get_sim_time


def word(label, sdi, data, ssm):
    """32 bits in wire order, label high bit first, all else low bit first, odd parity"""
    bits = [label >> i & 1 for i in range(7, -1, -1)]
    bits += [sdi >> i & 1 for i in range(2)]
    bits += [data >> i & 1 for i in range(19)]
    bits += [ssm >> i & 1 for i in range(2)]
    return bits + [1 - sum(bits) % 2]


async def talk(a, b, bits, bit, jitter=0, seed=1):
    """return to zero pulses, one on line a and zero on line b, then 4 bits of null"""
    rng = random.Random(seed)
    start = get_sim_time("ps") + jitter + 1
    for i, v in enumerate(bits):
        line = a if v else b
        for half in (0, 1):
            at = start + (i + half / 2) * bit + rng.uniform(-jitter, jitter)
            await Timer(max(1, round(at - get_sim_time("ps"))), "ps")
            line(1 - half)
    await Timer(round(start + (len(bits) + 4) * bit - get_sim_time("ps")), "ps")


def hear(log, bit):
    """words from times and levels, one is above null and zero below"""
    pulses = []
    for (t0, v), (t1, _) in zip(log, log[1:]):
        if v:
            assert abs(t1 - t0 - bit / 2) <= bit * 0.025, "pulse width"
            pulses.append((t0, int(v > 0)))
    words, last = [], None
    for t, v in pulses:
        n = None if last is None else (t - last) / bit
        if n is None or n > 1.5:
            assert n is None or n >= 5, "less than 4 bits of null"
            words.append([])
        else:
            assert abs(n - 1) <= 0.01, "bit rate"
        words[-1].append(v)
        last = t
    return words
