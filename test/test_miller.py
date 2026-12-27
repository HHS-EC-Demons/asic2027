# SPDX-License-Identifier: Apache-2.0
"""modified miller code of iso 14443 a at 106 kbit/s, and plain miller code, where a mark is an edge"""

import random

import cocotb

from chip import fresh
from pulse import collect, now, start_all, trace_uo, us

BIT = 128 / 13.56       # us
# bytes of a frame, and whether only 7 bits go
FRAMES = [([0x26], True), ([0x93, 0x20], False), ([0x00] * 4, False), ([0xFF] * 4, False),
          (random.Random(7).choices(range(256), k=8), False), ([0x52], True)]


def bits(data, short):
    """a 0 starts and ends a frame, low bit goes first with odd parity after each byte"""
    out = [0]
    for b in data:
        v = [b >> i & 1 for i in range(8)]
        out += v[:7] if short else v + [1 - sum(v) % 2]
    return out + [0]


def marks(bits):
    """a 1 has a mark half way, a 0 has one at its start unless a 1 came before"""
    return [i + b / 2 for i, b in enumerate(bits) if b or not i or not bits[i - 1]]


def words(data, short):
    return [0x900 | b for b in data[:-1]] + [(0x800 if short else 0xA00) | data[-1]]


def heard(data, short):
    return [0x8700 | data[0]] if short else data + [0x8000]


async def send(c, pin, bits, rate, plain, pause=2.5):
    start = now()
    for m in marks(bits):
        await us(start + m * BIT / rate - now())
        if plain:
            c.set_ui(pin, 1 - (c.ui >> pin & 1))
        else:
            c.set_ui(pin, 0)
            await us(pause)
            c.set_ui(pin, 1)
    await us(start + (len(bits) + 3) * BIT / rate - now())


@cocotb.test()
@cocotb.parametrize(plain=[0, 1])
async def both_ways(dut, plain):
    """a sender and two receivers at once"""
    c = await fresh(dut)
    await start_all(c, "miller_tx", "miller_rx", ("miller_rx", {"ui0": "ui1", 1: 2}), PLAIN=plain)
    out = trace_uo(c, 0)
    for f in FRAMES:
        await c.push(0, words(*f))
        slow = cocotb.start_soon(send(c, 0, bits(*f), 0.98, plain, 2.1))
        await send(c, 1, bits(*f), 1.02, plain, 2.9)
        await slow
        for q in (1, 2):
            assert await collect(c, q, len(heard(*f))) == heard(*f)
    times = [t for t, _ in (out.edges[1:] if plain else out.pulses(0))]
    for f in FRAMES:
        want = marks(bits(*f))
        got, times = times[:len(want)], times[len(want):]
        assert all(abs(t - got[0] - m * BIT) < 0.05 * BIT for t, m in zip(got, want))
        assert not times or times[0] - got[-1] > 2.4 * BIT, "frames are too close"
    assert not times
    assert plain or all(2.06 <= w <= 2.99 for _, w in out.pulses(0))
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(plain=[0, 1])
async def errors(dut, plain):
    c = await fresh(dut)
    await c.run("miller_rx", PLAIN=plain)

    async def say(b, want):
        await send(c, 0, b, 1.0, plain)
        assert await collect(c, 1, len(want)) == want
        assert await c.pull(1) == [None]

    good = bits([0x35, 0xC1], False)
    await say(good[:9] + [1 - good[9]] + good[10:], [0x135, 0xC1, 0x8000])      # wrong parity
    await say(good[:15] + [0], [0x35, 0x8501])      # 5 bits of a second byte
    await say(good[:9] + [0], [0x135, 0xFF00])      # no parity
    await say(good, [0x35, 0xC1, 0x8000])
    assert (await c.status())["late"] == 0
