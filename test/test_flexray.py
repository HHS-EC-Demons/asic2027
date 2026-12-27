# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer, with_timeout

from board import Board, now
from chip import fresh, program
from flexray import BIT, TXEN, Bus, bits, frame, words
from pulse import collect, us

r = random.Random(17)
SLOT = 30                   # us
OWN = [bytes(16), bytes([255] * 16), r.randbytes(16)]
CYCLES = [62, 63, 0]


async def setup(dut, rate=1, skew=0, **defs):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.load(program("flexray", SLOT=SLOT * 60, SLOTS=3, **defs))
    await c.frame(10, addr=0, words=[0xB6BA, 0xD3, 0x50E, 0])
    await c.go()
    return c, b, Bus(b, rate, skew)


async def heard(c, body, bad=0):
    """next frame our chip gives to its host"""
    at, size = await collect(c, 1, 2, every=2)
    assert size == bad * 0x100 + len(body) // 2 + 1
    got = await c.read(at, size & 0xFF)
    assert [*got[:-1], got[-1] & 0xFF00] == words(body)


@cocotb.test()
@cocotb.parametrize((("rate", "skew"), [(1, 0), (0.9985, -30), (1.0015, 43)]))
async def follows(dut, rate, skew):
    """a sync frame in slot 1, another node in slot 2 and our chip in slot 4, clocks and pads at their limits"""
    c, b, bus = await setup(dut, rate, skew)
    said = []
    for cycle, own in zip(CYCLES, OWN):
        await c.push(0, words(frame(4, own)))
        await us(5)
        start = now()
        for slot, size in (1, 6), (2, 12):
            await Timer(max(1, round(start + (slot - 1) * SLOT * 1e6 * rate - now())), "ps")
            said.append(frame(slot, r.randbytes(size), cycle, sync=slot == 1))
            await bus.say(bits(said[-1]))
        at, got = await with_timeout(bus.hear(), 200, "us")
        said.append(frame(4, own, cycle))
        assert got == bits(said[-1])
        assert abs(at - start - 3 * SLOT * 1e6 * rate) < 200000
    for body in said:
        await heard(c, body)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def sizes(dut):
    """channel b with longest and shortest payload, longest and shortest start, and a low tail as in dynamic slots,
    a second frame begins at last place with room in memory"""
    c, b, bus = await setup(dut, 0.9985, SEED_LOW=0xB3D5, SEED_HIGH=0xF7)
    for body, start, tail in ((frame(1, bytes([255] * 244)), 9, 0), (frame(2047, r.randbytes(254)), 15, 25),
                              (frame(5, null=1), 3, 0), (frame(60, bytes(20), cycle=21), 9, 1)):
        await bus.say(bits(body, "b", start=start) + [0] * tail)
        await heard(c, body)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def refuses(dut):
    """after broken sync frames our chip stays silent, and a collision symbol is no frame at all"""
    c, b, bus = await setup(dut)
    own = r.randbytes(10)
    await c.push(0, words(frame(4, own)))
    body = frame(1, r.randbytes(8), 5, sync=1)
    good = bits(body)
    slip = good[:51] + [1] + good[52:]          # second bit before a byte is high
    for out, whole in ((bits(body, spoil=0x800000), 7), (bits(frame(1, body[5:], 5, 1, spoil=1)), 7),
                       (good[:75], 3), (slip, 2), ([0] * 30, None)):
        await bus.say(out)
        if whole:
            assert (await collect(c, 1, 2, every=2))[1] == 0x100 + whole
        await us(4 * SLOT)
        assert await c.pull(1) == [None] and not b.since[TXEN]
    start = now()
    await bus.say(good)
    at, got = await with_timeout(bus.hear(), 200, "us")
    assert got == bits(frame(4, own, 5)) and abs(at - start - 3 * SLOT * 1e6) < 2 * BIT
    assert (await c.status())["late"] == 0
