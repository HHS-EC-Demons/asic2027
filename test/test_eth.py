# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import eth
import ping
from chip import fresh, program

SENDING, LOST, REPLIES = 200, 202, 203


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
    size = (n + 1) // 2
    first = min(size, 512 - at)     # rest wraps around
    words = await c.read(at, first)
    if size > first:
        words += await c.read(256, size - first)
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
@cocotb.parametrize(error=[-1e-4, 1e-4], jitter=[0, 7000])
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
    log = cocotb.start_soon(eth.watch(c, 1_200_000_000))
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
    c = await begin(dut)
    log = cocotb.start_soon(eth.watch(c, 17_000_000_000))
    await c.go(program("eth").labels["send"])
    _, pulses = eth.hear(await log)
    assert len(pulses) == 2
    assert 8e9 <= pulses[1] - pulses[0] <= 24e9


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def answers_arp_and_ping(dut):
    me, my_ip = [0x02, 0, 0, 0, 0, 1], [10, 0, 0, 2]
    you, your_ip = [0x00, 0x1B, 0x21, 0xAA, 0xBB, 0xCC], [10, 0, 0, 77]
    c = await begin(dut, "answer")
    t = eth.Talker(lambda v: c.set_ui(0, v), -5e-5, 3000)
    log = cocotb.start_soon(eth.watch(c, 2_300_000_000))
    ask = ping.arp(1, you, your_ip, [0] * 6, my_ip, to=ping.BROADCAST)
    # carries out of a checksum in both ways, odd and even lengths
    data = [some(56), some(33), some(1), [0] * 32, [0xFF] * 200, []]
    pings = [ping.echo(8, you, your_ip, me, my_ip, d, seq) for seq, d in enumerate(data)]
    ignored = [ping.arp(1, you, your_ip, [0] * 6, [10, 0, 0, 3], to=ping.BROADCAST),
               ping.arp(2, you, your_ip, me, my_ip),
               ping.echo(8, you, your_ip, me, [10, 0, 1, 2], data[0]),
               ping.echo(8, you, your_ip, [2, 0, 0, 0, 0, 2], my_ip, data[0]),
               ping.echo(0, you, your_ip, me, my_ip, data[0]),
               ping.echo(8, you, your_ip, me, my_ip, data[0], proto=17),
               ping.echo(8, you, your_ip, me, my_ip, data[0], flags=0x20)]
    ends = []
    for f in [ask, ask] + pings[:3] + ignored + pings[3:]:
        await t.send(eth.packet(f))
        ends.append(get_sim_time("ps"))
        await Timer(9600, "ns")
        if f in pings:
            await Timer(len(f) * 800 + 20000, "ns")
    heard, _ = eth.hear(await log)
    want = [ping.arp(2, me, my_ip, you, your_ip)] * 2
    want += [ping.echo(0, me, my_ip, you, your_ip, d, seq) for seq, d in enumerate(data)]
    assert [f[2] for f in heard] == [eth.packet(f) for f in want]
    assert heard[0][0] - ends[0] < 100e6
    assert await c.read(REPLIES) == [len(want)]
    assert (await c.status())["late"] == 0
