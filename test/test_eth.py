# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import eth
import ping
from chip import GATES, asm, fresh, program

SENDING, LOST, REPLIES, CRASHES, DROPPED, FULL = 200, 202, 203, 209, 210, 211
OLDER = 500     # behind our program


def some(n, seed=0):
    rng = random.Random(n + seed)
    return [rng.randrange(256) for _ in range(n)]


async def begin(dut, *entries, full=0, **defs):
    c = await fresh(dut)
    c.set_ui(0, 0)
    prog = program("eth", **defs)
    await c.load(prog)
    await c.write(FULL, [full])
    for e in entries:
        await c.go(prog.labels[e])
    return c


async def give(c, frame):
    while (await c.read(SENDING)) != [0]:
        await c.cycles(50)
    b = frame + [0xEE] * (len(frame) % 2)       # a stray byte must not go out
    await c.write(0, [lo | hi << 8 for lo, hi in zip(b[::2], b[1::2])])
    await c.push(0, [len(frame)])


async def take(c, n, tries=300):
    at, size = await c.drain(1, 2, tries)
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
    c.half = 4      # a queue holds 16 words, so a faster host has to look for room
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
    c = await begin(dut, "send", "hear", full=1)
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
    c = await begin(dut, "answer", full=1)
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


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def waits_for_a_free_wire(dut):
    """a host gives a frame while another station sends, so ours has to begin 9.6 us after its end"""
    c = await begin(dut, "send", "hear")
    t = eth.Station(c)
    log = cocotb.start_soon(eth.watch(c, 1_600_000_000))
    ends = []
    for wait in (20, 60, 120):
        theirs, ours = some(150, wait), some(70, wait)
        talk = cocotb.start_soon(t.send(eth.packet(theirs)))
        await Timer(wait, "us")
        await give(c, ours)
        assert await talk == 0
        ends.append(get_sim_time("ps"))
        assert await take(c, 150) == theirs
        await Timer(100, "us")
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(some(70, wait)) for wait in (20, 60, 120)]
    for (start, _, _), end in zip(heard, ends):
        assert 96 * eth.BT - 1000 <= start - end <= 250 * eth.BT
    assert await c.read(CRASHES) == [0] and (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def starts_beside_a_frame(dut):
    """our program starts while another station sends, so our first frame has to wait for an end of this one"""
    c, labels = await begin(dut), program("eth").labels
    await c.load(asm.assemble("mov p, 30000\nloop: jmp loop"), OLDER)
    t = eth.Station(c)
    log = cocotb.start_soon(eth.watch(c, 1_800_000_000))
    ends = []
    for wait in (20, 60, 100):
        for _ in range(asm.SLOTS):          # an older program leaves something in every slot
            await c.go(OLDER)
        await c.stop()
        talk = cocotb.start_soon(t.send(eth.packet(some(300, wait))))
        await Timer(wait, "us")
        for entry in ("hear", "send"):
            await c.go(labels[entry])
        await give(c, some(60, wait))
        assert not talk.done() and await talk == 0
        ends.append(get_sim_time("ps"))
        await Timer(100, "us")
        await c.stop()
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(some(60, wait)) for wait in (20, 60, 100)]
    for (start, _, _), end in zip(heard, ends):
        assert 96 * eth.BT - 1000 <= start - end <= 250 * eth.BT
    assert await c.read(CRASHES) == [0] and (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def pulses_beside_a_frame(dut):
    """our first link pulse comes while eight copies look for a byte start, and still lasts 100 ns"""
    c, labels = await begin(dut), program("eth").labels
    t = eth.Station(c)
    for i in range(16):
        log = cocotb.start_soon(eth.watch(c, 60_000_000))
        talk = cocotb.start_soon(t.send(eth.packet(some(46, i)), soon=True))
        await Timer(20_000 + 50 * i, "ns")          # one byte lasts 800 ns
        for entry in ("hear", "send"):
            await c.go(labels[entry])
        assert await talk == 0
        heard, pulses = eth.hear(await log)
        assert not heard and len(pulses) == 1
        assert (await c.status())["late"] == 0
        await c.stop()


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(seed=[1, 2, 3])
async def both_begin_at_once(dut, seed):
    """each station notices a crash, both send again later, and each frame arrives once"""
    c = await begin(dut, "send", "hear")
    t, rng = eth.Station(c, rng_error(seed), seed), random.Random(seed)
    log = cocotb.start_soon(eth.watch(c, 9_000_000_000))
    ours, tries = [], 0
    for i in range(8):
        ours.append(some(60 + 9 * i, seed))
        theirs = some(64 + 7 * i, seed + 9)
        await give(c, ours[-1])
        await Timer(rng.randrange(8000, 14000), "ns")
        tries += await t.send(eth.packet(theirs), soon=t.since is None or get_sim_time("ps") - t.since < 8 * eth.BT)
        assert await take(c, len(theirs)) == theirs
        while await c.read(SENDING) != [0]:
            await Timer(20, "us")
        await Timer(20, "us")
    heard, broken = eth.hear_crashed(await log)
    assert [f[2] for f in heard] == [eth.packet(f) for f in ours]
    assert t.crashes == len(broken) == (await c.read(CRASHES))[0] == tries > 0
    assert all(n < 512 for n in broken)
    assert await c.read(DROPPED) == [0] and (await c.status())["late"] == 0
    dut._log.info(f"SHARED {len(heard)} frames each way after {len(broken)} crashes")


def rng_error(seed):
    return random.Random(seed).choice([-1e-4, 1e-4])


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def link_pulses_are_no_crash(dut):
    c = await begin(dut, "send", "hear")
    t = eth.Talker(lambda v: c.set_ui(0, v))
    ours = some(256)
    log = cocotb.start_soon(eth.watch(c, 1_000_000_000))
    await give(c, ours)
    for _ in range(20):
        await t.pulse()
        await Timer(11, "us")
    assert [f[2] for f in eth.hear(await log)[0]] == [eth.packet(ours)]
    assert await c.read(CRASHES) == [0] and (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def gives_up_after_16_crashes(dut):
    """another station sends whenever ours does, and once this ends our next frame goes out"""
    c = await begin(dut, "send", "hear", SLOT=60)
    t = eth.Station(c)
    log = cocotb.start_soon(eth.watch(c, 12_000_000_000))
    await give(c, some(60))
    for _ in range(16):
        while t.since is None:
            await Timer(1, "us")
        await t.halves([1, 0] * 40, False)
        c.set_ui(0, 0)
        while t.since is not None:
            await Timer(1, "us")
    await give(c, some(80))
    heard, broken = eth.hear_crashed(await log)
    assert [f[2] for f in heard] == [eth.packet(some(80))] and len(broken) == 16
    assert await c.read(CRASHES, 2) == [16, 1] and (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(seed=[1, 2])
async def answers_on_a_shared_link(dut, seed):
    """a station which asks three times in a row, so its next question and our answer begin at once"""
    me, my_ip = [0x02, 0, 0, 0, 0, 1], [10, 0, 0, 2]
    you, your_ip = [0x00, 0x1B, 0x21, 0xAA, 0xBB, 0xCC], [10, 0, 0, 77]
    c = await begin(dut, "answer")
    t, rng = eth.Station(c, rng_error(seed), seed), random.Random(seed)
    log = cocotb.start_soon(eth.watch(c, 8_000_000_000))
    want = []
    for seq in range(12):
        data = some(rng.randrange(120), seq)
        await t.send(eth.packet(ping.echo(8, you, your_ip, me, my_ip, data, seq)))
        want.append(eth.packet(ping.echo(0, me, my_ip, you, your_ip, data, seq)))
        while seq % 3 == 2 and await c.read(REPLIES) != [seq + 1]:
            await Timer(rng.randrange(1, 9), "us")
    heard, broken = eth.hear_crashed(await log)
    assert [f[2] for f in heard] == want
    assert t.crashes == len(broken) == (await c.read(CRASHES))[0] > 0
    assert (await c.status())["late"] == 0
    dut._log.info(f"SHARED {len(heard)} answers after {len(broken)} crashes")


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GATES)
async def hears_a_clock_far_off(dut):
    """a contest answer names a demo board whose clock was 92 ppm off, so how far off may a sender be"""
    c = await begin(dut, "hear")
    most = {"faster": 0, "slower": 0}
    for name, way in ("faster", -1), ("slower", 1):
        for ppm in (1000, 5000, 10000, 20000, 40000, 80000):
            t = eth.Talker(lambda v: c.set_ui(0, v), way * ppm / 1e6)
            try:
                for n in (60, 301):
                    body = some(n, ppm)
                    await t.send(eth.packet(body))
                    assert await take(c, n, 40) == body
            except AssertionError:
                break
            most[name] = ppm
    print("OFF " + ", ".join(f"hears a sender up to {ppm} ppm {name}" for name, ppm in most.items()))
    assert min(most.values()) >= 1000
