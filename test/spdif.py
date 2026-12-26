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


async def record(chip, n):
    """n edges of uo0, first a fall to rest, which does not count"""
    out = []
    level = chip.uo(0)
    while len(out) <= n:
        await chip.dut.uo_out.value_change
        if chip.uo(0) != level:
            level ^= 1
            out.append(get_sim_time("ps"))
    return out[1:]


def measure(edges):
    """cell length and largest distance of an edge from an even grid"""
    ui = 1e12 / 48000 / 128
    at = [0]
    for a, b in zip(edges, edges[1:]):
        n = round((b - a) / ui)
        assert 1 <= n <= 3, f"{(b - a) / 1e3} ns between edges"
        at.append(at[-1] + n)
    # least squares, so no single edge sets a slope
    mt, mk = sum(edges) / len(edges), sum(at) / len(at)
    real = sum((k - mk) * (t - mt) for t, k in zip(edges, at)) / sum((k - mk) ** 2 for k in at)
    off = [t - mt - (k - mk) * real for t, k in zip(edges, at)]
    return real, (max(off) - min(off)) / 2, at


def parse(edges):
    """subframes as preamble, sample, valid, user, status"""
    _, _, at = measure(edges)
    flips = [0] * (at[-1] + 1)
    for k in at:
        flips[k] = 1
    marks = {}
    for name, levels in PREAMBLES.items():
        lv = [0] + [int(c) for c in levels]
        marks[tuple(a ^ b for a, b in zip(lv, lv[1:]))] = name
    k = 0
    while tuple(flips[k:k + 8]) not in marks:
        k += 1
    out = []
    while k + 64 <= len(flips):
        name = marks[tuple(flips[k:k + 8])]
        slots = []
        for i in range(k + 8, k + 64, 2):
            assert flips[i], "no edge at start of a bit"
            slots.append(flips[i + 1])
        assert sum(slots) % 2 == 0, "odd parity"
        out.append((name, sum(b << i for i, b in enumerate(slots[:24])), slots[24] == 0, slots[25], slots[26]))
        k += 64
    return out
