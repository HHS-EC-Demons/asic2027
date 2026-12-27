# SPDX-License-Identifier: Apache-2.0
"""outside tlc5620 and its controller, limits from a data sheet of 1 MHz, 50 ns around clk and 250 ns pulses"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import CLK_PS, fresh

HOLD = 0x800


def word(output, double, value):
    return output << 9 | double << 8 | value


def sample(seed, n):
    r = random.Random(seed)
    return [word(i % 4, r.getrandbits(1), r.getrandbits(8)) for i in range(n)]


def orders(seed):
    return [word(0, 0, 0), word(1, 1, 255), word(2, 0, 0x55) | HOLD, word(3, 1, 0xAA) | HOLD,
            word(0, 1, 128)] + sample(seed, 10)


class Dac:
    def __init__(self, board, first=UO):
        self.b = board
        self.clk, self.data, self.load, self.ldac = range(first, first + 4)
        self.bits = 0
        self.held = [0] * 4
        self.log = []               # all outputs after each move
        self.fell = self.rose = -10**9
        self.fastest = 10**12
        for f in (self.shift, self.loads, self.shows):
            cocotb.start_soon(f())

    async def shift(self):
        b = self.b
        while True:
            await b.fall(self.clk)
            t = now()
            assert t - self.fell >= 999_900, "clk is above 1 MHz"
            assert b.level[self.load] and t - self.rose >= 50_000, "clk too soon after load"
            self.fastest = min(self.fastest, t - self.fell)
            self.fell = t
            b.still(self.data, 50)
            self.bits = (self.bits << 1 | b.level[self.data]) & 0x7FF
            await Timer(50, "ns")
            assert b.since[self.data] <= t, "data moved too soon after clk"

    async def pulse(self, wire):
        t = now()
        await self.b.rise(wire)
        assert now() - t >= 250_000, "pulse is too short"

    async def loads(self):
        b = self.b
        while True:
            await b.fall(self.load)
            assert now() - self.fell >= 50_000, "load too soon after clk"
            self.held[self.bits >> 9] = self.bits
            if not b.level[self.ldac]:
                self.log.append(list(self.held))
            await self.pulse(self.load)
            self.rose = now()

    async def shows(self):
        b = self.b
        while True:
            await b.fall(self.ldac)
            assert b.level[self.load], "ldac fell during load"
            self.log.append(list(self.held))
            await self.pulse(self.ldac)


class Controller:
    """data is right from 60 ns before a falling clk to 60 ns after, load comes as soon or as late as allowed"""

    def __init__(self, board, period, late, first=UI):
        self.b = board
        self.clk, self.data, self.load, self.ldac = range(first, first + 4)
        self.half = period // 2
        self.wait = period - 60 - 250 if late else 60
        self.bits = 0
        for w, v in ((self.clk, 0), (self.data, 0), (self.load, 1), (self.ldac, 1)):
            board.drive(w, v)

    async def frame(self, v, n=11):
        """gives 11 bits which a real part would use"""
        b = self.b
        for i in reversed(range(n)):
            bit = v >> i & 1
            b.drive(self.clk, 1)
            b.drive(self.data, 1 - bit)
            await Timer(self.half - 60, "ns")
            b.drive(self.data, bit)
            await Timer(60, "ns")
            b.drive(self.clk, 0)
            if i == 0:
                self.loaded = cocotb.start_soon(self.pulse(self.load, self.wait))
            await Timer(60, "ns")
            b.drive(self.data, 1 - bit)
            await Timer(self.half - 60, "ns")
            self.bits = (self.bits << 1 | bit) & 0x7FF
        return self.bits

    async def pulse(self, wire, wait=0):
        if wait:
            await Timer(wait, "ns")
        self.b.drive(wire, 0)
        await Timer(250, "ns")
        self.b.drive(wire, 1)

    async def update(self):
        await self.loaded
        await self.pulse(self.ldac)


@cocotb.test()
@cocotb.parametrize(half=[30, 60])
async def tlc5620_controller(dut, half):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("tlc5620_ctrl", HALF=half)
    d = Dac(b)
    await c.push(0, orders(half))
    want, out = [], [0] * 4
    for w in orders(half):
        out[w >> 9 & 3] = w & 0x7FF
        if not w & HOLD:
            want.append(list(out))
    while len(d.log) < len(want):
        await c.cycles(1000)
    await c.cycles(half * 40)
    assert d.log == want
    assert abs(d.fastest - 2 * half * CLK_PS) < 50
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(period=[1000, 1700], late=[0, 1])
async def tlc5620_target(dut, period, late):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    h = Controller(b, period, late)
    await c.run("tlc5620_dac")
    # with ldac low each load moves an output
    b.drive(h.ldac, 0)
    await Timer(2, "us")
    words = [word(1, 0, 255), word(3, 1, 255), word(1, 0, 0), word(3, 0, 0), *sample(period + late, 8)]
    for v in words:
        await h.frame(v)
    assert await c.drain(1, len(words)) == words
    await h.frame(v)
    assert await c.pull(1) == [None]        # nothing new
    # with ldac high four outputs wait for a pulse
    b.drive(h.ldac, 1)
    for v in (word(2, 1, 1), word(0, 1, 0x80), word(3, 0, 0x7F), word(1, 1, 0xFE)):
        await h.frame(v)
    assert await c.pull(1) == [None]
    await h.frame(word(0, 0, 0x81))
    await h.update()
    assert await c.drain(1, 4) == [word(0, 0, 0x81), word(1, 1, 0xFE), word(2, 1, 1), word(3, 0, 0x7F)]
    # 5 bits push older ones on, and of 14 bits only last 11 count
    b.drive(h.ldac, 0)
    await Timer(2, "us")
    short = await h.frame(0b10110, 5)
    assert await c.drain(1, 1) == [short]
    assert await h.frame(0b101 << 11 | word(2, 0, 0xC3), 14) == word(2, 0, 0xC3)
    assert await c.drain(1, 1) == [word(2, 0, 0xC3)]
    assert (await c.status())["late"] == 0
