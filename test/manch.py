# SPDX-License-Identifier: Apache-2.0
"""outside manchester station, plain as in ieee 802.3 and differential as in ieee 802.5, in ps"""

import random

from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time


def halves(bits, differential, at=0):
    """two levels per bit"""
    out = []
    for b in bits:
        if differential:
            if not b:
                at ^= 1
            out.append(at)
            at ^= 1
            out.append(at)
        else:
            out += [1 - b, b]
    return out


async def send(line, levels, rate, before, after, jitter=0.0, seed=1):
    """levels at half bit steps, each edge off by up to jitter bits"""
    rng = random.Random(seed)
    half = 0.5e12 / rate
    start = get_sim_time("ps") + half
    last = before
    for i, v in enumerate(levels + [after]):
        if v != last:
            at = start + (i + rng.uniform(-2, 2) * jitter) * half
            await Timer(max(1, round(at - get_sim_time("ps"))), "ps")
            line(v)
            last = v
    # quiet for four bits
    await Timer(round(start + (len(levels) + 8) * half - get_sim_time("ps")), "ps")


async def record(chip, rate, quiet):
    """half bit levels of one frame on uo0, until no edge for quiet bits"""
    half = 0.5e12 / rate
    level = chip.uo(0)
    out, first = [], None
    while True:
        change = chip.dut.uo_out.value_change
        if first is None:
            await change
        else:
            timer = Timer(round(quiet * 2 * half), "ps")
            if await First(change, timer) is timer:
                return out + [level]
        if chip.uo(0) == level:
            continue
        now = get_sim_time("ps")
        if first is None:
            first, end = now, now
        else:
            n = round((now - end) / half)
            assert abs(now - end - n * half) < 100, "edge out of place"
            out += [level] * n
            end = now
        level ^= 1


def inside(levels, differential):
    """bits from levels that begin with an edge inside a bit"""
    last = levels[0]
    out = [1 if differential else last]
    for a, b in zip(levels[1::2], levels[2::2]):
        assert a != b, "no edge inside a bit"
        out.append(int(a == last) if differential else b)
        last = b
    return out
