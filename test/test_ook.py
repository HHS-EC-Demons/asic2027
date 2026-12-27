# SPDX-License-Identifier: Apache-2.0
"""weather sensors of oregon scientific v3, on-off keying with manchester at 1024 bits a second, a 1 is on then off

24 ones, 0 1 0 1, then digits of 4 bits low bit first, then a sum of these digits in 8 bits
"""

import random

import cocotb

from chip import fresh
from pulse import collect, now, start_all, trace_uo, us

BIT = 1e6 / 1024        # us
r = random.Random(7)


def weather(channel, code, low, temperature, humidity):
    """digits of a thgr810 sensor, whose id is f824, 10 for a tenth of a degree, a battery flag"""
    t = abs(temperature)
    return [0xF, 8, 2, 4, channel, code >> 4, code & 15, 4 * low, t % 10, t // 10 % 10, t // 100,
            8 * (temperature < 0), humidity % 10, humidity // 10, 0]


def bits(digits, ones=24, more=0):
    total = sum(digits) + more
    return [1] * ones + [0, 1, 0, 1] + [v >> i & 1 for v in digits + [total & 15, total >> 4] for i in range(4)]


async def sensor(c, pin, bits, bit, less=0.0):
    """on times are shorter by less bits, as on a real receiver"""
    start = now()
    for i, b in enumerate(bits):
        for half in (0, 0.5):
            on = b ^ (half > 0)
            await us(start + (i + half + less * on) * bit - now())
            c.set_ui(pin, on)
    await us(start + len(bits) * bit - now())
    c.set_ui(pin, 0)


def check(out, bits, bit):
    """edges within 1 percent of a bit, or 50 ppm"""
    halves = [v for b in bits for v in (b, 1 - b)]
    want = [(i / 2, v) for i, (u, v) in enumerate(zip([0] + halves, halves + [0])) if u != v]
    edges = out.edges[1:]
    for (t, v), (at, level) in zip(edges, want, strict=True):
        assert v == level and abs((t - edges[0][0]) / bit - at) < 0.01 + 5e-5 * at, f"{v} at {t}"


SENT = [weather(2, 0x5C, 0, 215, 47), weather(3, 0xA1, 1, -137, 98)]
HEARD = [weather(1, 0xFF, 0, 8, 100 - 1), weather(5, 0x00, 1, -5, 2)]


async def begin(dut, *names, **defs):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await start_all(c, *names, **defs)
    return c, trace_uo(c, 0)


@cocotb.test()
async def both_ways(dut):
    """10 times faster, and other sensors are 3 percent slower and faster with on times of 0.36 bits"""
    c, out = await begin(dut, "ook_tx", "ook_rx", HALF=2930, BIT=5859)
    for sent, heard, rate in zip(SENT, HEARD, (0.97, 1.03)):
        start = len(out.edges) - 1
        await c.push(0, [len(sent)] + sent)
        await sensor(c, 0, bits(heard), BIT / 10 / rate, 0.14)
        assert await collect(c, 1, 16) == heard + [0x100]
        await us(BIT)
        out.edges, edges = out.edges[start:], out.edges
        check(out, bits(sent), BIT / 10)
        out.edges = edges
    assert (await c.status())["late"] == 0


@cocotb.test()
async def errors(dut):
    """80 times faster"""
    c, _ = await begin(dut, "ook_rx", BIT=732)
    good = HEARD[0]

    async def say(bits, want):
        await sensor(c, 0, bits, BIT / 80, 0.14)
        await us(50)
        assert await collect(c, 1, len(want)) == want
        assert await c.pull(1) == [None]

    await say(bits(good), good + [0x100])
    await say(bits(good, more=1), good + [0x200])           # wrong checksum
    await say(bits(good)[:49], good[:5] + [0x200])          # stops inside a digit
    await say(bits(good, ones=10), [])                      # too short a start
    for _ in range(300):                                    # noise, then a sensor
        c.set_ui(0, 1 - (c.ui & 1))
        await us(r.uniform(1, 15))
    c.set_ui(0, 0)
    await us(100)
    while (await c.pull(1))[0] is not None:
        pass
    await c.write(0, [12])                                  # a thermometer has 3 digits less
    await say(bits(good[:12]), good[:12] + [0x100])
    assert (await c.status())["late"] == 0


@cocotb.test()
async def real_speed(dut):
    """silence and a start at 1024 bits a second"""
    c, out = await begin(dut, "ook_tx")
    await c.push(0, [15, 0xF])
    await us(18 * BIT)
    out.edges = out.edges[:19]
    check(out, [1] * 9, BIT)
    assert (await c.status())["late"] == 0
