# SPDX-License-Identifier: Apache-2.0
"""messages of a qi device by load, 2 kbit/s within 4 percent, an edge starts each bit and a 1 has one more"""

import random

import cocotb

from chip import fresh
from pulse import collect, now, start_all, trace_uo, us

BIT = 500               # us
r = random.Random(4)
PACKETS = [[0x01, 0xC8], [0x03, 0xF5], [0x51, 0x0A, 0x00, 0x00, 0x43, 0x00],
           [0x71, 0x12, 0x00, 0xFF, 0x7F, 0xFF, 0x00, 0xA5], [0xE2] + [r.randrange(256) for _ in range(20)]]


def bits(packet, lead=11, flip=0):
    """bytes low bit first with a start bit, odd parity and a stop bit, then a checksum"""
    check = flip
    for b in packet:
        check ^= b
    out = [1] * lead
    for b in packet + [check]:
        v = [b >> i & 1 for i in range(8)]
        out += [0] + v + [1 - sum(v) % 2, 1]
    return out


def edges(bits):
    """times in bits, one more ends a last bit"""
    return [i + h for i, b in enumerate(bits) for h in (0, 0.5)[:1 + b]] + [len(bits)]


async def play(c, bits, bit):
    start = now()
    for t in edges(bits):
        await us(start + t * bit - now())
        c.set_ui(0, 1 - (c.ui & 1))
    await us(4 * bit)


def check(trace, packets, bit):
    """each edge within 1 percent of a bit, or 50 ppm"""
    times = [t for t, _ in trace.edges[1:]]
    for p in packets:
        want = edges(bits(p))
        got, times = times[:len(want)], times[len(want):]
        assert all(abs(t - got[0] - e * bit) < (0.01 + 5e-5 * e) * bit for t, e in zip(got, want, strict=True))
        assert not times or times[0] - got[-1] > 4 * bit
    assert not times


@cocotb.test()
async def real_rate(dut):
    c = await fresh(dut)
    await start_all(c, "qi_device", "qi_charger")
    out = trace_uo(c, 0)
    await c.push(0, [0x01, 0x5A])
    await play(c, bits([0x05, 0x64]), BIT / 0.96)
    assert await collect(c, 1, 3) == [0x05, 0x64, 0x100]
    check(out, [[0x01, 0x5A]], BIT)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def all_lengths(dut):
    """20 times faster"""
    c = await fresh(dut)
    await start_all(c, "qi_device", "qi_charger", HALF=750, BIT=1500)
    out = trace_uo(c, 0)
    for i, p in enumerate(PACKETS):
        await c.push(0, p[:16])
        job = cocotb.start_soon(play(c, bits(p, 11 + 7 * (i % 3)), 25 * (0.96 if i % 2 else 1.04)))
        await us(2000)
        await c.push(0, p[16:])
        assert await collect(c, 1, len(p) + 1) == p + [0x100]
        await job
    for p in ([0x81] + [0xFF] * 8, [0x20, 0, 0], [0x7F, *range(7)], [0x02, 0x00]):
        await play(c, bits(p, 4), 25)                       # 4 ones are enough
        assert await collect(c, 1, len(p) + 1) == p + [0x100]
    await us(1000)
    check(out, PACKETS, 25)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def errors(dut):
    c = await fresh(dut)
    await c.run("qi_charger", BIT=1500)

    async def say(b, want):
        await play(c, b, 25)
        assert await collect(c, 1, len(want)) == want
        assert await c.pull(1) == [None]

    p = [0x03, 0x14]                                        # no 4 ones in a row
    good = bits(p)
    await say(bits(p, flip=0x10), p + [0x200])              # wrong checksum
    await say(good[:31] + [1 - good[31]] + good[32:], [0x03, 0x200])        # wrong parity of a second byte
    await say(good[:32] + [0], [0x03, 0x200])               # no stop bit
    await say(good[:27], [0x03, 0x200])                     # cut short
    await say(bits(p, 3), [])                               # 3 ones are no preamble
    await say(good, p + [0x100])
    assert (await c.status())["late"] == 0
