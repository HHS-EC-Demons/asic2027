# SPDX-License-Identifier: Apache-2.0
"""dcf77 time code as ptb describes it, a mark of 100 ms is a 0 and one of 200 ms a 1"""

import random
from datetime import datetime

import cocotb

from chip import fresh
from pulse import collect, now, start_all, trace_uo, us

TENTH = 20              # us for 100 ms, so 5000 times faster
WINTER = 4              # seconds 16 to 19, change of time soon, summer, winter, leap second soon
SENT = [(datetime(2024, 2, 29, 0, 0), 0x0000, 2), (datetime(2026, 12, 31, 23, 59), 0x5A5A, WINTER)]
HEARD = [(datetime(2099, 8, 8, 8, 8), 0xFFFE, 11), (datetime(2000, 1, 1, 0, 0), 0, WINTER)]


def bcd(v):
    return v // 10 << 4 | v % 10


def words(t, special, flags):
    return [special, flags, bcd(t.minute), bcd(t.hour), bcd(t.day) | t.isoweekday() << 6,
            bcd(t.month) | bcd(t.year % 100) << 5]


def bits(t, special, flags):
    """59 bits, low ones first, with even parity over minutes, hours and date"""
    low = lambda v, n: [v >> i & 1 for i in range(n)]
    even = lambda b: b + [sum(b) % 2]
    date = low(bcd(t.day), 6) + low(t.isoweekday(), 3) + low(bcd(t.month), 5) + low(bcd(t.year % 100), 8)
    return low(special, 16) + low(flags, 4) + [1] + even(low(bcd(t.minute), 7)) + even(low(bcd(t.hour), 6)) + even(date)


async def radio(c, pin, *minutes):
    """marks of a receiver module, each up to 25 ms too short or too long, second 59 has none"""
    r = random.Random(pin)
    start = now()
    for minute in minutes:
        for b in minute + [None]:
            if b is not None:
                c.set_ui(pin, 1)
                await us((b + 1 + r.uniform(-0.25, 0.25)) * TENTH)
                c.set_ui(pin, 0)
            start += 10 * TENTH
            await us(start - now())


@cocotb.test()
async def both_ways(dut):
    """a sender, and four receivers which start inside a minute"""
    c = await fresh(dut)
    first, second = (bits(*m) for m in HEARD)
    before = [0, 1] * 8                                     # while programs go into memory
    for pin, minute in enumerate((
            first,
            first[:28] + [1 - first[28]] + first[29:],      # parity of minutes
            first[:40] + [None] + first[41:],               # a mark got lost
            first + [0])):                                  # one too many
        c.set_ui(pin, 0)
        cocotb.start_soon(radio(c, pin, before, minute, second))
    await start_all(c, "dcf77_tx", "dcf77_rx", *(("dcf77_rx", {"ui0": f"ui{i}", 1: i + 1}) for i in (1, 2, 3)),
                    TICK=240, TENTH=5)
    out = trace_uo(c, 0)
    await c.push(0, [w for m in SENT for w in words(*m)])
    good = [words(*m) for m in HEARD]
    assert await collect(c, 1, 12) == good[0] + good[1]
    assert await collect(c, 2, 7) == [0x8000] + good[1]
    assert await collect(c, 3, 8) == [0x8000, 0x8000] + good[1]
    assert await collect(c, 4, 7) == [0x8000] + good[1]
    for q in (1, 2, 3, 4):
        assert await c.pull(q) == [None]
    want = [(60 * i + s, b + 1) for i, m in enumerate(SENT) for s, b in enumerate(bits(*m))]
    got = out.pulses(1)
    for (t, w), (s, n) in zip(got, want, strict=True):
        assert abs(t - got[0][0] - s * 10 * TENTH) < 1.5 and abs(w - n * TENTH) < 0.01
    assert (await c.status())["late"] == 0


@cocotb.test()
async def real_ticks(dut):
    """ticks of 1 ms, but only 2 instead of 100 in 100 ms"""
    c = await fresh(dut)
    await c.run("dcf77_tx", TENTH=2)
    out = trace_uo(c, 0)
    await c.push(0, [0x0002, 0, 0, 0, 0, 0])
    await us(26000)
    (a, w), (b, x) = out.pulses(1)
    assert abs(w - 2000) < 0.2 and abs(x - 4000) < 0.3 and abs(b - a - 20000) < 1
    assert (await c.status())["late"] == 0
