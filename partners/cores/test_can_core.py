# SPDX-License-Identifier: Apache-2.0
"""our chip beside a can controller of opencores.org, whose registers follow philips' sja1000"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Lock, Timer

import can
from can import Frame
from chip import fresh
from test_can import KBIT, heard, result, words

TIMING = {1000: (0x00, 0x14), 500: (0x00, 0x1C), 250: (0x01, 0x1C), 125: (0x03, 0x1C)}      # as usual with 16 MHz
STATUS, TIMING0, CODE, MASK, FRAME, DIVIDER = 2, 6, 16, 20, 16, 31


class Controller:
    """its driver, over an 8 bit bus with shared address and data"""

    def __init__(self, dut, bus, kbit, error):
        self.dut, self.timing, self.turn, self.got = dut, TIMING[kbit], Lock(), []
        cocotb.start_soon(Clock(dut.other_clk, 2 * round(31250 * (1 + error)), "ps").start())
        dut.rx.value = 1

        def hear(level):
            dut.rx.value = level
        self.drive = bus.attach(hear)

    async def start(self):
        d = self.dut
        for wire in (d.ale, d.rd, d.wr, d.held, d.put):
            wire.value = 0
        d.other_rst.value = 1
        for _ in range(5):
            await FallingEdge(d.other_clk)
        d.other_rst.value = 0
        await self.write(DIVIDER, 0x80)     # frames with 11 and 29 bit ids
        for i in range(2):
            await self.write(TIMING0 + i, self.timing[i])
        for i in range(4):                  # takes every id
            await self.write(CODE + i, 0)
            await self.write(MASK + i, 0xFF)
        await self.write(0, 0)
        cocotb.start_soon(self.talk())
        cocotb.start_soon(self.listen())

    async def talk(self):
        while True:
            await self.dut.tx.value_change
            self.drive(int(self.dut.tx.value))

    async def address(self, at):
        d = self.dut
        await FallingEdge(d.other_clk)
        d.put.value, d.held.value, d.ale.value = at, 1, 1
        await FallingEdge(d.other_clk)
        d.ale.value = 0

    async def write(self, at, v):
        async with self.turn:
            d = self.dut
            await self.address(at)
            d.put.value, d.wr.value = v, 1
            await FallingEdge(d.other_clk)
            await FallingEdge(d.other_clk)
            d.wr.value, d.held.value = 0, 0

    async def read(self, at):
        async with self.turn:
            d = self.dut
            await self.address(at)
            d.held.value, d.rd.value = 0, 1
            await FallingEdge(d.other_clk)
            await FallingEdge(d.other_clk)
            v = int(d.port.value)
            d.rd.value = 0
            return v

    async def send(self, f):
        while not await self.read(STATUS) & 4:
            await Timer(5, "us")
        ident = (f.ident << 3).to_bytes(4, "big") if f.ext else (f.ident << 5).to_bytes(2, "big")
        for i, v in enumerate([f.ext << 7 | f.remote << 6 | f.length, *ident, *f.data]):
            await self.write(FRAME + i, v)
        await self.write(1, 1)

    async def listen(self):
        while True:
            await Timer(5, "us")
            if not await self.read(STATUS) & 1:
                continue
            head = await self.read(FRAME)
            ext, remote, length = bool(head & 0x80), bool(head & 0x40), head & 15
            wide = 4 if ext else 2
            raw = [await self.read(FRAME + 1 + i) for i in range(wide + (0 if remote else min(length, 8)))]
            await self.write(1, 4)
            ident = int.from_bytes(raw[:wide], "big") >> (3 if ext else 5)
            self.got.append(Frame(ident, raw[wide:], ext, remote, length))

    def stored(self):
        """only a whole frame clears this count, so after an error its next frame stores 8 bytes turned by so many places"""
        return int(self.dut.other.i_can_bsp.byte_cnt.value)

    async def errors(self):
        """its counters, 128 or more means trouble"""
        return [await self.read(14), await self.read(15)]


async def begin(dut, kbit, error=0.0, bit=None, poly=0x4CD1):
    c = await fresh(dut)
    await c.frame(10, addr=2, words=[poly, 0])
    bus = can.Bus(60)
    other = Controller(dut, bus, kbit, error)
    witness = can.Node(bus, kbit * 1000)    # reads each frame off these wires, and never drives them
    witness.drive = lambda level: None
    cocotb.start_soon(can.attach_chip(bus, c))
    cocotb.start_soon(witness.run())
    await other.start()
    await c.run("can", BIT=KBIT[kbit] if bit is None else bit)
    await Timer(30e6 / kbit, "ns")          # a node may talk once it saw 11 high bits
    return c, bus, other, witness


def some(rnd, most=8):
    ext, remote = rnd.random() < 0.5, rnd.random() < 0.2
    n = rnd.randint(0, most)
    data = [] if remote else [rnd.choice([0, 0xFF, rnd.getrandbits(8)]) for _ in range(n)]
    return Frame(rnd.getrandbits(29 if ext else 11), data, ext, remote, n)


async def talk(c, bus, other, witness, kbit, rounds, rnd):
    ours, theirs = [some(rnd) for _ in range(rounds)], [some(rnd) for _ in range(rounds)]
    before = await other.errors()
    for a, b in zip(ours, theirs):
        await c.push(0, words(a))
        await other.send(b)
        await heard(c, [b], 3000)
        assert await result(c) == 0
    await Timer(20e6 / kbit, "ns")
    assert other.got == ours, other.got
    assert sorted(map(str, witness.got)) == sorted(map(str, ours + theirs)), witness.got
    assert witness.errors == [], witness.errors
    after = await other.errors()
    assert all(a <= b for a, b in zip(after, before)), (before, after)
    assert await c.pull(1) == [None] and (await c.status())["late"] == 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.005, 0.005])
async def both_ways(dut, kbit, error):
    await talk(*await begin(dut, kbit, error), kbit, 12 if kbit > 250 else 5, random.Random(kbit))


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 500, 250, 125])
async def finds_its_rate(dut, kbit):
    """our chip knows no rate until this controller sends, and nobody answers before"""
    c, bus, other, witness = await begin(dut, kbit, bit=0)
    rnd = random.Random(kbit + 1)
    first = some(rnd)
    await other.send(first)
    await heard(c, [first], 3000)
    await Timer(20e6 / kbit, "ns")
    witness.got.clear()
    witness.errors.clear()
    await talk(c, bus, other, witness, kbit, 3, rnd)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 250])
async def one_wins(dut, kbit):
    """both start on one bit after a frame of a third node, ids differ in one random bit, and a lower id has to win"""
    c, bus, other, witness = await begin(dut, kbit)
    third = can.Node(bus, kbit * 1000)
    cocotb.start_soon(third.run())
    rnd, won, ours = random.Random(kbit), 0, []
    for i in range(12 if kbit > 250 else 5):
        opening = Frame(rnd.getrandbits(11), [rnd.getrandbits(8) for _ in range(8)])
        ext = rnd.random() < 0.7
        ident = rnd.getrandbits(29 if ext else 11)
        a, b = [Frame(v, [rnd.getrandbits(8)], ext) for v in (ident, ident ^ 1 << rnd.randrange(29 if ext else 11))]
        third.send(opening)
        await Timer(20e6 / kbit, "ns")
        await c.push(0, words(a))
        await other.send(b)
        await heard(c, [opening, b], 3000)
        assert await result(c) == 0
        await Timer(5e6 / kbit, "ns")
        assert witness.got[-3:] == [opening, *sorted([a, b], key=lambda f: f.ident)], witness.got[-3:]
        won += a.ident < b.ident
        ours += [opening, a]
    assert other.got == ours and witness.errors == [] and await c.pull(1) == [None]
    dut._log.info(f"CAN {kbit} kbit/s, our chip won {won} fights and lost {i + 1 - won}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 250])
async def spoiled(dut, kbit):
    """somebody pulls one high bit low inside each frame, then its sender has to repeat this frame"""
    c, bus, other, witness = await begin(dut, kbit)
    rnd, spoil, most = random.Random(kbit), bus.attach(lambda level: None), [0, 0]
    for i in range(10 if kbit > 250 else 4):
        f = Frame(rnd.getrandbits(11), [rnd.getrandbits(8) for _ in range(8)])
        await (c.push(0, words(f)) if i % 2 else other.send(f))
        while bus.level:
            await Timer(50, "ns")
        await Timer(rnd.randint(25, 80) * 1_000_000 // kbit, "ns")
        for level in (1, 0):                # up to a rise, which starts a high bit
            while bus.level == level:
                await Timer(50, "ns")
        spoil(0)
        await Timer(1_000_000 // kbit, "ns")
        spoil(1)
        await Timer(12_000_000 // kbit, "ns")
        turn = other.stored()
        if i % 2:
            assert await result(c) == 0
            await Timer(20e6 / kbit, "ns")
            other.got[-1].data = other.got[-1].data[turn:] + other.got[-1].data[:turn]
            assert other.got[-1] == f
        else:
            await heard(c, [f], 3000)
        most = [max(a, b) for a, b in zip(most, await other.errors())]
    assert len(other.got) == (i + 1) // 2 and await c.pull(1) == [None]
    assert len(witness.errors) > i, witness.errors
    assert 0 < max(most) < 128, most
    dut._log.info(f"CAN {kbit} kbit/s, {i + 1} frames spoiled, each came once, error counters at most {most}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def wrong_check(dut):
    """this controller takes no frame of a chip whose crc uses another polynomial"""
    c, bus, other, witness = await begin(dut, 1000, poly=0x4CD1 ^ 0x100)
    await c.push(0, words(Frame(0x123, [1])))
    assert await result(c) == 1
    assert other.got == [] and (await other.errors())[0] > 0
