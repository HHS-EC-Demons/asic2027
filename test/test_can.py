# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import can
from can import Frame
from chip import fresh

KBIT = {1000: 60, 500: 120, 250: 240, 125: 480}
STD = [Frame(0x123, [0xDE, 0xAD, 0xBE, 0xEF, 0x00, 0xFF, 0x55, 0x01]), Frame(0x000, []),
       Frame(0x7FF, [0xFF] * 8), Frame(0x000, [0x00] * 8), Frame(0x2AA, [], remote=True, length=5)]
EXT = [Frame(0x1ABCDEF5, [1, 2, 3], ext=True), Frame(0x00000000, [0x7E], ext=True),
       Frame(0x1FFFFFFF, [], ext=True, remote=True, length=8), Frame(0x0F0F0F0F, [0x80] * 8, ext=True)]


def words(f):
    """a frame as queue 0 and queue 1 carry it"""
    head = [f.length | f.remote << 4 | f.ext << 5]
    ident = [f.ident >> 16, f.ident & 0xFFFF] if f.ext else [f.ident]
    return head + ident + f.data


async def begin(dut, bit, delay=60):
    c = await fresh(dut)
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    bus = can.Bus(delay)
    cocotb.start_soon(can.attach_chip(bus, c))
    await c.run("can", BIT=bit)
    return c, bus


async def heard(c, frames):
    for f in frames:
        assert await c.drain(1, len(words(f))) == words(f), f


async def give(c, frame):
    """queue holds 16 words, so wait for room"""
    while (await c.status())["queues"] & 1:
        await c.cycles(100)
    await c.push(0, words(frame))


@cocotb.test()
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.01, 0.01])
async def hears(dut, kbit, error):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000, error)
    cocotb.start_soon(node.run())
    frames = STD + EXT if kbit > 250 else [STD[0], EXT[3]]
    for f in frames:
        node.send(f)
    await heard(c, frames)
    await Timer(20e6 / kbit, "ns")
    assert node.sent == frames and node.errors == []
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.01, 0.01])
async def sends(dut, kbit, error):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000, error)
    cocotb.start_soon(node.run())
    frames = STD + EXT if kbit > 250 else [STD[0], EXT[3]]
    for f in frames:
        await give(c, f)
        assert await c.drain(2, 1, 4000) == [0]
    await Timer(5e6 / kbit, "ns")
    assert node.got == frames and node.errors == []
    assert await c.pull(1) == [None], "own frames must not come back"
    assert (await c.status())["late"] == 0
