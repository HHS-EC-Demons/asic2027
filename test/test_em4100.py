# SPDX-License-Identifier: Apache-2.0
"""em4100 tags, 64 bits of 64, 32 or 16 field cycles each, a 1 is low then high"""

import random

import cocotb

from chip import fresh, program
from pulse import collect, now, start_all, trace_uo, us

CYCLE = 8               # us at 125 kHz
r = random.Random(8)
TAGS = [0x0102ABCDEF, 0, 0xFFFFFFFFFF, r.getrandbits(40), r.getrandbits(40)]


def words(tag):
    return [tag >> 32, tag >> 16 & 0xFFFF, tag & 0xFFFF]


def bits(tag):
    """nine ones, ten rows of 4 bits with even parity, 4 parities of columns and a 0"""
    rows = [[tag >> i + k & 1 for k in (3, 2, 1, 0)] for i in range(36, -4, -4)]
    return [1] * 9 + [b for v in rows for b in v + [sum(v) % 2]] + [sum(v) % 2 for v in zip(*rows)] + [0]


async def field(c, pin, cycle):
    while True:
        for v in (1, 0):
            c.set_ui(pin, v)
            await us(cycle / 2)


async def tag(c, pin, bits, bit, wobble=0.0):
    """each edge is off by up to wobble bits"""
    start, noise = now(), random.Random(pin)
    for i in range(2 * len(bits)):
        await us(start + (i / 2 + noise.uniform(-wobble, wobble)) * bit - now())
        c.set_ui(pin, bits[i // 2] ^ 1 - i % 2)
    await us(start + len(bits) * bit - now())


def check(edges, bits, bit):
    """a tag has no clock of its own, so each edge follows field within a few clocks"""
    halves = [v for b in bits for v in (1 - b, b)]
    want = [(i * bit / 2, v) for i, (u, v) in enumerate(zip([0] + halves, halves)) if u != v]
    for (t, v), (at, level) in zip(edges, want):
        assert v == level and abs(t - edges[0][0] - at + want[0][0]) < 0.05, f"{v} at {t}, wanted {level}"
    assert len(edges) >= len(want)


@cocotb.test()
async def real_rate(dut):
    """our tag with 64 cycles a bit, while three readers hear tags with 64, 32 and 16"""
    c = await fresh(dut)
    for i in range(4):
        c.set_ui(i, 0)
    rates = {1: 64, 2: 32, 3: 16}
    await start_all(c, "em4100_tag", *(("em4100_read", {"ui0": f"ui{i}", 1: i, "30720": str(480 * n)})
                                       for i, n in rates.items()))
    out = trace_uo(c, 0)
    await c.write(0, words(TAGS[0]))
    cocotb.start_soon(field(c, 0, CYCLE))
    for i, n in rates.items():
        cocotb.start_soon(tag(c, i, [0] + bits(TAGS[i + 1]) * (64 // n), n * CYCLE))
    await us(65.5 * 64 * CYCLE)
    for i, n in rates.items():
        assert await collect(c, i, 256 // n) == (words(TAGS[i + 1]) + [0x100]) * (64 // n)
        assert await c.pull(i) == [None]
    check(out.edges[1:], bits(TAGS[0]) + [1], 64 * CYCLE)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def numbers(dut):
    """in a field 4 times faster, a tag has 32 or 16 cycles a bit"""
    c = await fresh(dut)
    cocotb.start_soon(field(c, 0, CYCLE / 4))
    out = trace_uo(c, 0)
    for number, half in zip(TAGS[1:], (8, 8, 8, 16)):
        await c.stop()
        await c.load(program("em4100_tag", HALF=half))
        await c.write(0, words(number))
        start = len(out.edges)
        await c.go()
        await us(65.5 * half * CYCLE / 2)
        edges = out.edges[start:]
        check(edges[edges[0][1] == 0:], bits(number) + [1], half * CYCLE / 2)
        assert (await c.status())["late"] == 0


@cocotb.test()
async def errors(dut):
    """a reader for bits of 8 us, and each edge of a tag is up to 5 percent of a bit off"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("em4100_read", BIT=480)

    async def say(frames, *want, bit=8):
        await us(100)
        await tag(c, 0, [0] + sum(frames, []), bit, 0.05)
        for w in want:
            assert await collect(c, 1, len(w)) == w
        assert await c.pull(1) == [None]

    for number, bit in ((TAGS[1], 8.8), (TAGS[2], 7.2), (TAGS[3], 8.8), (TAGS[4], 7.2)):
        await say([bits(number)] * 2, *[words(number) + [0x100]] * 2, bit=bit)
    good, right = bits(TAGS[3]), words(TAGS[3])
    flip = lambda *at: [b ^ (i in at) for i, b in enumerate(good)]
    for at in (13, 60, 63):                                 # parity of a row, of a column, and a last 0
        await say([flip(at), good], right + [0x200], right + [0x100])
    other = words(TAGS[3] ^ 1 << 38)
    await say([flip(10), good], other + [0x200], right + [0x100])
    await say([flip(10, 13), good], other + [0x200], right + [0x100])       # a row looks right, a column does not
    await say([good[:62] + good[63:], good, good], right + [0x200], right + [0x100])    # a lost bit
    await say([good[:30]], right[:1] + [0x200])             # cut short
    await say([good], right + [0x100])
    assert (await c.status())["late"] == 0
