# SPDX-License-Identifier: Apache-2.0

import random
from binascii import crc_hqx

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from chip import fresh
from line import Line
from pulse import us

BIT = 200000            # ps, 5 mbit/s
SIZES = [1, 4, 8, 12, 16, 32, 64, 36]
r = random.Random(84)


def sipi(tag, command, *data):
    """register access of an upper layer, on channel 0 with its own crc"""
    b = bytes([tag << 5 | command, 0, *data])
    return [*b, *crc_hqx(b, 0xFFFF).to_bytes(2, "big")]


def frame(channel, payload, cts=0):
    """header and payload"""
    return [SIZES.index(len(payload)) << 5 | channel << 1 | cts, *payload]


ADDRESS = 0xF0, 0x00, 0x35, 0x54
SMALL = [frame(0, [0x00], 1),                                   # a ping
         frame(4, sipi(1, 6, *ADDRESS, 0xDE, 0xAD, 0x00, 0xFF), 1),     # write 4 bytes
         frame(4, sipi(2, 2, *ADDRESS), 1),                     # read 4 bytes
         frame(4, sipi(3, 8))]                                  # acknowledge
LARGE = [frame(4, sipi(4, 23, *r.choices(range(256), k=32))), frame(5, r.choices(range(256), k=64)),
         frame(6, [0xFF] * 32), frame(7, [0x00] * 16)]


def words(data):
    """words of a frame for our chip and from our chip"""
    pay = data[1:] + [0] * (len(data) % 2 ^ 1)
    return [data[0]] + [hi << 8 | lo for hi, lo in zip(pay[::2], pay[1::2])]


class Far:
    def __init__(self, c, off=0.0):
        self.c, self.bit, self.end = c, BIT * (1 - off), 0
        self.line = Line(lambda: c.uo(0), c.dut.uo_out)
        self.same = Line(lambda: c.uo(0) ^ c.uo(1), c.dut.uo_out)
        cocotb.start_soon(self.line.run())
        cocotb.start_soon(self.same.run())

    async def say(self, data, sync=0xA84B, rest=3):
        """sync, bytes high bit first, a sleep bit and some rest, all low"""
        whole = [sync >> 8, sync & 255, *data]
        start = get_sim_time("ps")
        for i, b in enumerate([v >> k & 1 for v in whole for k in reversed(range(8))] + [0] * rest):
            self.c.set_ui(0, b)
            await Timer(round(start + (i + 1) * self.bit - get_sim_time("ps")), "ps")

    async def heard(self):
        """next frame from our chip, taken from middle of each bit"""
        while (t := self.line.after(self.end, 1)) is None:
            await us(1)
        bit = lambda i: self.line.at(t + round((i + 0.5) * BIT))
        byte = lambda i: int("".join(str(bit(i * 8 + k)) for k in range(8)), 2)
        await Timer(24 * BIT, "ps")
        n = SIZES[byte(2) >> 5]
        await Timer((8 * n + 2) * BIT, "ps")
        self.end = t + (8 * n + 25) * BIT
        assert [byte(0), byte(1)] == [0xA8, 0x4B] and not bit(24 + 8 * n)
        assert all(abs((e - t + BIT // 2) % BIT - BIT // 2) < 5000 for e in self.line.between(t, self.end))
        return [byte(2 + i) for i in range(n + 1)]


async def setup(dut, off=0.0):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("lfast")
    return c, Far(c, off)


async def finish(c, far):
    assert set(far.same.levels) == {1}, "both outputs were equal"
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def sends(dut):
    """small frames without a pause, then all sizes one by one"""
    c, far = await setup(dut)
    c.half = 4      # a queue holds 16 words, so a faster host has to look for room
    for group in SMALL, *([data] for data in SMALL + LARGE):
        await c.push(0, [w for data in group for w in words(data)])
        for data in group:
            assert await far.heard() == data
    await finish(c, far)


@cocotb.test()
@cocotb.parametrize(off=[-0.0005, 0.0005])
async def hears(dut, off):
    """all sizes with a clock 0.05 percent off, with a wrong sync pattern and a spike in between"""
    c, far = await setup(dut, off)

    async def talk():
        await far.say(SMALL[1], sync=0xA84A)
        await far.say([], sync=0x8000, rest=20)
        c.set_ui(0, 1)
        await Timer(50, "ns")
        c.set_ui(0, 0)
        await us(1)
        for data in SMALL + LARGE:
            await far.say(data)

    cocotb.start_soon(talk())
    want, got = [w for data in SMALL + LARGE for w in words(data)], []
    for _ in c.polls(18):
        got += [v for v in await c.pull(1, 8) if v is not None]
    assert got == want
    await finish(c, far)


@cocotb.test()
async def both_ways(dut):
    """frames cross on both wires"""
    c, far = await setup(dut, 0.0005)

    async def talk(data):
        await us(5)
        await far.say(data)

    for out, back in zip(SMALL, SMALL[::-1]):
        other = cocotb.start_soon(talk(back))
        await c.push(0, words(out))
        assert await far.heard() == out
        await other
        assert await c.pull(1, len(words(back))) == words(back)
    await finish(c, far)
