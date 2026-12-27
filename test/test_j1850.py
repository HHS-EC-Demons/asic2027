# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import j1850
from chip import fresh
from j1850 import crc8
from pulse import collect, trace_uo, us

SENT = [[0x68, 0x6A, 0xF1, 0x09, 0x02], [0x00] * 5, [0xFF] * 11]


async def setup(dut, speed):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.frame(10, addr=2, words=[0xB8, 0])
    await c.run("j1850", US=60 // speed)
    return c, j1850.Bus(c, speed)


def words(data):
    return data[:-1] + [data[-1] | 0x100]


@cocotb.test()
@cocotb.parametrize(speed=[1, 4])
async def takes_turns(dut, speed):
    """frames of our chip, then frames of an outside node with its pulses at both limits"""
    c, bus = await setup(dut, speed)
    out = trace_uo(c, 0)
    rnd = random.Random(speed)
    sent = SENT if speed == 4 else SENT[:2]
    for data in sent:
        await c.push(0, words(data))
        assert await collect(c, 2, 1) == [0]
    heard = [(j1850.NARROW, 4), (j1850.WIDE, 4)]
    if speed == 4:
        heard += [(j1850.SHORTEST, 11), (j1850.LONGEST, 1)]
    for times, n in heard:
        data = [rnd.randrange(256) for _ in range(n)]
        assert await bus.send(data, times)
        assert await collect(c, 1, n) == words(data)
    await us(500)
    assert await c.pull(1) == [None], "a node keeps its own frames to itself"
    assert j1850.frames(out.edges, speed) == [d + [crc8(d)] for d in sent]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def shares_a_bus(dut):
    """both start at once, a 0 wins over a 1 at any place, and a loser sends again"""
    c, bus = await setup(dut, 4)
    mine = [0x68, 0x6A, 0xF1, 0x22]
    first, second, last = [0x48, 0x01, 0x02], [0x28, 0xFF], [0x68, 0x6A, 0xF1, 0x23, 0x00]
    await us(100)
    await c.push(0, words(mine))
    assert await bus.send(first, idle=0)
    assert await bus.send(second, j1850.SHORTEST, idle=285)
    assert await bus.send(mine[:3] + [0x02], j1850.LONGEST, idle=285)
    assert not await bus.send(last, idle=0)
    assert await bus.send(last)
    assert await collect(c, 2, 1) == [0]
    others = [first, second, mine[:3] + [0x02], last]
    assert await collect(c, 1, sum(map(len, others))) == [w for d in others for w in words(d)]
    want = others[:3] + [mine, last]
    got = j1850.frames(bus.edges, 4, (34, 96), (96, 163))
    assert got == [d + [crc8(d)] for d in want]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def broken_frames(dut):
    c, bus = await setup(dut, 4)
    good = [0x10, 0x20, 0x30, 0x40]
    bits = j1850.to_bits(good + [crc8(good)])
    await bus.send(good, crc=crc8(good) ^ 1)
    await bus.quiet(300)
    await bus.start()
    await bus.pulses(bits[:-4])                             # cut inside a byte
    await bus.quiet(300)
    await bus.start()
    await bus.hold(0, 20)                                   # shorter than any bit
    await bus.hold(1, 64)
    await bus.pulses(bits)
    await bus.quiet(300)
    await bus.hold(1, 800)                                  # break
    await bus.hold(0, 0)
    assert await collect(c, 1, 3) == [0x200] * 3
    await bus.send(good)
    await bus.hold(0, 200)
    await bus.hold(1, 64)
    await bus.pulses(bits[:8])                              # an answer in same frame
    assert await bus.send(good)
    assert await collect(c, 1, 8) == words(good) * 2
    await us(200)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0
