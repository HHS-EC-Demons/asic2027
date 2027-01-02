# SPDX-License-Identifier: Apache-2.0
"""programs/ping.s, a small ethernet station, alone and beside eleven threads which never rest"""

import os
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import eth
import ping
from chip import asm, fresh, program

MAC, ANSWERS, SIZE, TOP, FRAME = 0, 10, 11, 256, 24
ME, MY_IP = [0x02, 0, 0, 0, 0, 1], [10, 0, 0, 2]
YOU, YOUR_IP = [0x00, 0x1B, 0x21, 0xAA, 0xBB, 0xCC], [10, 0, 0, 77]
MOST = TOP - FRAME - 1 - 4 - 42     # bytes of a longest ping it answers
SEED = os.environ.get("FUZZ_SEED") or "1"


def some(r, n):
    return [r.randrange(256) for _ in range(n)]


class Link:
    """a chip with our station, and a talker at its other end"""

    def __init__(self, c, error=0.0, jitter=0):
        self.c, self.late = c, 0
        self.t = eth.Talker(lambda v: c.set_ui(0, v), error, jitter)

    async def idle(self):
        """until our station listens again"""
        await Timer(2, "us")
        while await self.c.read(SIZE) != [0]:
            await Timer(5, "us")
        self.late |= (await self.c.status())["late"]
        await Timer(5, "us")

    async def ask(self, body, **how):
        await self.t.send(body, **how)
        end = get_sim_time("ps")
        await self.idle()
        return end


async def begin(dut, busy=0, error=0.0, jitter=0):
    c = await fresh(dut)
    c.set_ui(0, 0)
    prog = await c.run("ping")
    if busy:
        at = len(prog.code)
        await c.load(asm.assemble("spin: jmp spin", "spin", first=at), at)
        for _ in range(busy):
            await c.go(at)
    await Timer(20, "us")
    return c, Link(c, error, jitter)


def who(ip=MY_IP, to=ping.BROADCAST):
    return ping.arp(1, YOU, YOUR_IP, [0] * 6, ip, to=to)


def here(mac=ME, ip=MY_IP):
    return ping.arp(2, mac, ip, YOU, YOUR_IP)


def call(data, seq=1, mac=ME, ip=MY_IP, **how):
    return ping.echo(8, YOU, YOUR_IP, mac, ip, data, seq, **how)


def back(data, seq=1, mac=ME, ip=MY_IP, **how):
    return ping.echo(0, mac, ip, YOU, YOUR_IP, data, seq, **how)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(busy=[0, 11])
async def answers(dut, busy):
    """arp and pings of many lengths, from a clock 100 ppm off whose edges move by up to 7 ns"""
    r = random.Random(f"{SEED} {busy}")
    error = r.choice((-1e-4, 1e-4))
    c, link = await begin(dut, busy, error, 7000)
    log = cocotb.start_soon(eth.watch(c, 7_000_000_000 if busy else 4_000_000_000))
    asked, want = [], []
    for i, data in enumerate([None, some(r, 56), [0xFF] * 32, [0] * 33, None, some(r, 1), [], some(r, MOST), some(r, r.randrange(MOST)),
                              some(r, r.randrange(MOST))]):
        asked.append(await link.ask(eth.packet(who() if data is None else call(data, i)), lost=i % 9))
        want.append(eth.packet(here() if data is None else back(data, i)))
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == want
    waits = [start - end for (start, _, _), end in zip(heard, asked)]
    assert all(w >= 96 * eth.BT for w in waits), waits
    assert await c.read(ANSWERS) == [len(want)]
    assert link.late == 0
    cocotb.log.info(f"PING beside {busy} busy threads, {len(want)} answers, first bit {min(waits) / 1e6:.0f} to {max(waits) / 1e6:.0f} us after a question")


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def leaves_others_alone(dut):
    r = random.Random(SEED)
    c, link = await begin(dut)
    log = cocotb.start_soon(eth.watch(c, 4_500_000_000))
    data = some(r, 56)
    for body in (eth.packet(who(ip=[10, 0, 0, 3])), eth.packet(who(ip=[11, 0, 0, 2])), eth.packet(here()),
                 eth.packet(call(data, ip=[10, 0, 1, 2])), eth.packet(call(data, mac=[2, 0, 0, 0, 0, 2])),
                 eth.packet(call(data, mac=[6, 0, 0, 0, 0, 1])), eth.packet(call(data, mac=[2, 1, 0, 0, 0, 1])),
                 eth.packet(call(data, mac=ping.BROADCAST)), eth.packet(back(data)),
                 eth.packet(call(data, proto=17)), eth.packet(call(data, flags=0x20)), eth.packet(call(data, flags=0x01)),
                 eth.packet(call(data), spoil=1), eth.packet(who(), spoil=0x80), eth.packet(call(data))[:-1], eth.packet(call(data))[:50],
                 eth.packet(call(some(r, MOST + 1))), eth.packet(call(some(r, 400)))):
        await link.ask(body)
        assert await c.read(ANSWERS) == [0], bytes(body).hex()
    await link.ask(eth.packet(call(data)), cut=300)
    await link.ask(eth.packet(call(data)))
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(back(data))]
    assert link.late == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def waits_for_silence(dut):
    """somebody else sends right behind a question, so an answer has to wait until 9.6 us after its end"""
    r = random.Random(SEED)
    c, link = await begin(dut)
    log = cocotb.start_soon(eth.watch(c, 2_500_000_000))
    want, ends = [], []
    for n in (60, 300, 700):
        data = some(r, 40)
        await link.t.send(eth.packet(call(data)))
        await Timer(9600, "ns")
        ends.append(await link.ask(eth.packet(some(r, n))))
        want.append(eth.packet(back(data)))
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == want
    waits = [start - end for (start, _, _), end in zip(heard, ends)]
    assert all(w >= 96 * eth.BT for w in waits) and max(waits[1:]) < 200 * eth.BT, waits
    assert link.late == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def takes_a_new_address(dut):
    c, link = await begin(dut)
    log = cocotb.start_soon(eth.watch(c, 1_500_000_000))
    mac, ip = [0x0A, 0x1B, 0x2C, 0x3D, 0x4E, 0x5F], [192, 168, 7, 200]
    await link.ask(eth.packet(who()))
    await c.write(MAC, mac + ip)
    for f in who(), who(ip, to=mac), call([1, 2, 3], 5), call([1, 2, 3], 6, mac, ip):
        await link.ask(eth.packet(f))
    heard, _ = eth.hear(await log)
    assert [f[2] for f in heard] == [eth.packet(f) for f in (here(), here(mac, ip), back([1, 2, 3], 6, mac, ip))]
    assert link.late == 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def keeps_its_link_up(dut):
    """link pulses 8 to 24 ms apart, also while frames for others come"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    log = cocotb.start_soon(eth.watch(c, 19_000_000_000))      # a first pulse comes at once
    await c.run("ping")
    await Timer(20, "us")
    link = Link(c)
    for _ in range(16):
        await link.ask(eth.packet(who(ip=[10, 0, 0, 9])))
        await Timer(1, "ms")
    _, pulses = eth.hear(await log)
    gaps = [b - a for a, b in zip(pulses, pulses[1:])]
    assert gaps and all(8e9 <= g <= 24e9 for g in gaps), gaps
    assert link.late == 0


@cocotb.test()
async def fits_beside_much(dut):
    """docs say how small it is"""
    prog = program("ping")
    assert len(prog.code) == 181
