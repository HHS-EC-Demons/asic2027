# SPDX-License-Identifier: Apache-2.0
"""outside s/pdif equipment, written from iec 60958-1 and 60958-3, all timing in ps"""

import random

from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

# cell levels after a low cell
PREAMBLES = {"B": "11101000", "M": "11100010", "W": "11100100"}


def subframe(kind, sample, valid, user, status):
    """time slots 0 to 31 as 64 cells, sample has 24 bits"""
    slots = [sample >> i & 1 for i in range(24)] + [0 if valid else 1, user, status]
    slots.append(sum(slots) & 1)
    cells = [int(c) for c in PREAMBLES[kind]]
    at = cells[-1]
    for b in slots:
        cells += [at ^ 1, at ^ 1 ^ b]
        at = cells[-1]
    assert at == 0
    return cells


def cells(samples, status, first=0):
    """stereo pairs of 16 bit samples, status is 24 bytes"""
    out = []
    for n, (left, right) in enumerate(samples, first):
        c = status[n % 192 // 8] >> (n % 8) & 1
        out += subframe("M" if n % 192 else "B", left << 8, True, 0, c)
        out += subframe("W", right << 8, True, 0, c)
    return out


async def play(line, levels, rate=48000, jitter=0, flip=0):
    """jitter is most an edge moves, in ps"""
    rng = random.Random(3)
    ui = 1e12 / rate / 128
    start = get_sim_time("ps") + jitter + 1
    last = None
    for i, v in enumerate(levels):
        if v != last:
            at = start + i * ui + rng.uniform(-jitter, jitter)
            await Timer(max(1, round(at - get_sim_time("ps"))), "ps")
            line(v ^ flip)
            last = v


async def record(chip, n, timeout_us=200):
    """n edges of uo0"""
    out = []
    level = chip.uo(0)
    while len(out) < n:
        await chip.dut.uo_out.value_change
        if chip.uo(0) != level:
            level ^= 1
            out.append(get_sim_time("ps"))
    return out


