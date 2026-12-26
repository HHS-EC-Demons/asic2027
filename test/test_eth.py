# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import eth
from chip import fresh, program

SENDING, LOST = 200, 202


def some(n, seed=0):
    rng = random.Random(n + seed)
    return [rng.randrange(256) for _ in range(n)]


async def begin(dut, *entries):
    c = await fresh(dut)
    c.set_ui(0, 0)
    prog = program("eth")
    await c.load(prog)
    for e in entries:
        await c.go(prog.labels[e])
    return c


async def give(c, frame):
    while (await c.read(SENDING)) != [0]:
        await c.cycles(50)
    b = frame + [0xEE] * (len(frame) % 2)       # a stray byte must not go out
    await c.write(0, [lo | hi << 8 for lo, hi in zip(b[::2], b[1::2])])
    await c.push(0, [len(frame)])


async def take(c, n):
    at, size = await c.drain(1, 2, 300)
    assert size == n
    words = []
    for i in range((n + 1) // 2):
        words += await c.read(256 + (at + i) % 256)
    return [b for w in words for b in (w & 255, w >> 8)][:n]


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def sends(dut):
    c = await begin(dut, "send")
    frames = [some(60), some(61), some(14), some(15), [0xFF] * 100, some(256)]
    log = cocotb.start_soon(eth.watch(c, 1_200_000_000))
    for f in frames:
        await give(c, f)
    heard, pulses = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(f) for f in frames]
    for a, b in zip(heard, heard[1:]):
        assert b[0] - a[1] >= 96 * eth.BT - 1000, "frames too close"
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(error=[-1e-4, 0, 1e-4], jitter=[0, 7000])
async def hears(dut, error, jitter):
    c = await begin(dut, "hear")
    t = eth.Talker(lambda v: c.set_ui(0, v), error, jitter)
    for i, n in enumerate((60, 61, 100, 301, 508, 60)):
        await t.pulse()
        await Timer(2, "us")
        body = some(n)
        # a receiver may lose bits of a preamble while it wakes up
        await t.send(eth.packet(body), lost=i * 3)
        assert await take(c, n) == body
    # broken crc, one bit wrong, cut short, too short
    await t.send(eth.packet(some(60), spoil=1))
    await Timer(9600, "ns")
    await t.send(eth.packet(some(60)), cut=300)
    await Timer(9600, "ns")
    await t.send(eth.packet(some(60))[:40])
    await Timer(9600, "ns")
    # two frames with least gap
    a, b = some(60, 7), some(64, 8)
    await t.send(eth.packet(a))
    await Timer(9000, "ns")
    await t.send(eth.packet(b))
    assert await take(c, 60) == a
    assert await take(c, 64) == b
    assert await c.read(LOST) == [3]
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def both_ways_at_once(dut):
    c = await begin(dut, "send", "hear")
    t = eth.Talker(lambda v: c.set_ui(0, v), 5e-5, 3000)
    log = cocotb.start_soon(eth.watch(c, 500_000_000))
    out = [some(n, 3) for n in (80, 120, 60)]
    back = [some(n, 4) for n in (90, 60, 131)]
    for a, b in zip(out, back):
        await give(c, a)
        await t.send(eth.packet(b))
        assert await take(c, len(b)) == b
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(f) for f in out]
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def link_pulses(dut):
    c = await begin(dut, "send")
    _, pulses = eth.hear(await eth.watch(c, 34_000_000_000))
    assert len(pulses) == 2
    assert 8e9 <= pulses[1] - pulses[0] <= 24e9
