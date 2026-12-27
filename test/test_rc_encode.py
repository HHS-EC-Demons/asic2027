# SPDX-License-Identifier: Apache-2.0
"""radio remotes, a pulse is 1 or 3 units high in 4, and a sync of 1 unit high in 32 parts codes"""

import random

import cocotb

from chip import fresh
from pulse import collect, start_all, trace_uo, us

# pt2262 has two pulses for each of 12 inputs, ev1527 one for each of 20 address and 4 data bits
KEYS = ["01f0f110ff01", "110100101100010011100110"]


def pulses(key):
    return "".join({"0": "00", "1": "11", "f": "01"}[v] for v in key) if len(key) == 12 else key


def words(key):
    v = int(pulses(key), 2)
    return [v >> 16, v & 0xFFFF]


def cells(codes):
    """units high and low, with a sync before each code and after a last one"""
    out = [(1, 31)]
    for code in codes:
        out += [(3, 1) if b == "1" else (1, 3) for b in code] + [(1, 31)]
    return out


async def remote(c, pin, codes, unit, wobble=0.0):
    """each time is off by up to wobble"""
    r = random.Random(5)
    for cell in cells(codes):
        for level, n in zip((1, 0), cell):
            c.set_ui(pin, level)
            await us(n * unit * r.uniform(1 - wobble, 1 + wobble))


def check(got, cells, unit):
    """each edge of our chip within 1 percent of a unit, or 50 ppm"""
    at = got[0][0]
    for (t, w), (high, low) in zip(got, cells, strict=True):
        assert abs(t - at) < 0.01 * unit and abs(w - high * unit) < 0.01 * unit, f"{t}, {w} for {at}"
        at += (high + low) * unit * (1 - 4e-5)      # test clock is 40 ppm fast


async def begin(dut, *names, **defs):
    c = await fresh(dut)
    c.set_ui(0, 0)
    c.set_ui(1, 0)
    await start_all(c, *names, **defs)
    return c, trace_uo(c, 0)


@cocotb.test()
async def both_ways(dut):
    """10 times faster than common remotes, and two others are 30 percent slower and faster than ours"""
    c, out = await begin(dut, "remote_tx", "remote_rx", ("remote_rx", {"ui0": "ui1", 1: 2}), T=2100, TICK=120)
    codes = [pulses(k) for k in KEYS]
    await us(100)
    for k in KEYS:
        high, low = words(k)
        await c.push(0, [0x200 | high, low])
    slow = cocotb.start_soon(remote(c, 0, [codes[1]] * 2, 45.5, 0.1))
    await remote(c, 1, [codes[0]] * 3, 24.5, 0.1)
    await slow
    assert await collect(c, 1, 2) == words(KEYS[1])
    assert await collect(c, 2, 4) == words(KEYS[0]) * 2
    await us(8000)
    want = cells([codes[0]] * 2) + cells([codes[1]] * 2)
    got = out.pulses(1)
    n = len(want) // 2
    check(got[:n], want[:n], 35)
    check(got[n:], want[n:], 35)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def refusals(dut):
    """a code counts only when it comes twice with 24 pulses"""
    c, _ = await begin(dut, "remote_rx", TICK=120)
    r = random.Random(9)
    a = "".join(r.choice("01") for _ in range(24))
    b = a[:-1] + str(1 - int(a[-1]))
    await remote(c, 0, [a, b, a, a[1:], a, "0" * 24, "1" * 24, a + "0", a], 10)
    assert await c.pull(1) == [None]
    await remote(c, 0, ["1" * 24, "1" * 24, "0" * 24, "0" * 24], 10)
    assert await collect(c, 1, 4) == [0xFF, 0xFFFF, 0, 0]
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def real_speed(dut):
    """a sync and first pulses of a code at 350 us a unit"""
    c, out = await begin(dut, "remote_tx")
    await c.push(0, [0x1A0, 0])
    await us(350 * 38 + 20)
    check(out.pulses(1), cells(["10"])[:3], 350)
    assert (await c.status())["late"] == 0
