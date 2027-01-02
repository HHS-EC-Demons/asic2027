# SPDX-License-Identifier: Apache-2.0
"""outside sle4442 card and reader, limits from a data sheet

clk 7 to 50 kHz and 9 us each way, start and stop 4 us from clk, data 1 us before clk and shown 2.5 us after,
rst 20 to 50 us with a clk pulse or 5 us without, 124 or 255 clk cycles for a change
"""

import random

import cocotb
from cocotb.triggers import First, Timer

from board import UI, UO, Board, now
from chip import fresh

US = 1_000_000                  # in ps
READ, CODE, BITS, CHECK, UPDATE, SAFE, LOCK = 0x30, 0x31, 0x34, 0x33, 0x38, 0x39, 0x3C
FIRST = [0xA2, 0x13, 0x10, 0x91]


def low_first(data):
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    return [sum(v << i for i, v in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]


def content(seed):
    r = random.Random(seed)
    data = FIRST + [r.getrandbits(8) for _ in range(252)]
    data[0xF8:0xFB] = 0, 0xFF, 0x55
    return data


class Card:
    def __init__(self, board, rst=UO, clk=UO + 1, io=0):
        self.b = board
        self.rst, self.clk, self.io = rst, clk, io
        self.main = content(1)
        self.safe = [7, 0x12, 0x34, 0x56]
        self.kept = [1] * 32
        self.right = None           # bytes of a code shown since a try was spent
        self.one, self.both = 124, 255
        self.bits = self.out = None
        self.left = 0
        self.edge = 0
        self.at_reset = self.pulsed = None
        self.said = []

    def open(self):
        return self.right == {1, 2, 3}

    def drive(self, v):
        self.b.drive(self.io, None if v else 0, "card")

    async def run(self):
        b = self.b
        wires = self.rst, self.clk, self.io
        was = [b.level[w] for w in wires]
        while True:
            await First(*(b.moved[w].wait() for w in wires))
            rst, clk, io = new = [b.level[w] for w in wires]
            if rst != was[0]:
                self.reset(rst, clk)
            elif clk != was[1]:
                self.tick(rst, clk, io)
            elif io != was[2] and clk and self.out is None and not self.left:
                self.mark(io)
            was = new

    def reset(self, rst, clk):
        assert not clk, "rst moved while clk is high"
        if rst:
            self.at_reset, self.pulsed = now(), False
            self.drive(1)
            self.bits, self.out, self.left = None, None, 0
            return
        t = now() - self.at_reset
        if self.pulsed:
            assert 20 * US <= t <= 50 * US, f"rst was high for {t} ps"
            self.out = low_first(self.main[:4])
            cocotb.start_soon(self.show())
        else:
            assert t >= 5 * US

    def tick(self, rst, clk, io):
        t = now() - self.edge
        self.edge = now()
        assert t >= 9 * US, "clk is too fast"
        if rst:
            self.pulsed = True
        elif clk and self.bits is not None:
            self.b.still(self.io, 1000)
            self.bits.append(io)
        elif not clk and self.bits == []:
            assert now() - self.b.since[self.io] >= 4 * US, "start is too short"
        elif not clk and self.out is not None:
            cocotb.start_soon(self.show())
        elif not clk and self.left:
            self.left -= 1
            self.drive(self.left == 0)

    async def show(self):
        await Timer(2499, "ns")
        if self.out:
            self.drive(self.out.pop(0))
        elif self.out == []:
            self.drive(1)
            self.out = None

    def mark(self, io):
        assert now() - self.edge >= 4 * US, "start or stop too soon after clk"
        if not io:
            assert self.bits is None, "start inside a command"
            self.bits = []
            return
        bits, self.bits = self.bits, None
        assert len(bits) == 25 and bits[24] == 0, f"stop after {len(bits)} clk"
        op, a, v = to_bytes(bits[:24])
        self.said.append((op, a, v))
        if op == READ:
            self.out = low_first(self.main[a:])
        elif op == CODE:
            self.out = low_first(self.safe if self.open() else [self.safe[0], 0, 0, 0])
        elif op == BITS:
            self.out = list(self.kept)
        else:
            self.left = self.change(op, a, v) + 1

    def change(self, op, a, v):
        if op == CHECK:
            if self.right is not None and self.safe[a] == v:
                self.right.add(a)
            return 2
        if op == SAFE:
            old = self.safe[a]
            if not self.open():
                assert a == 0
                v &= old
                self.right = set()
            self.safe[a] = v & 7 if a == 0 else v
        elif not self.open() or a < 32 and not self.kept[a]:
            return 2
        elif op == UPDATE:
            old, self.main[a] = self.main[a], v
        elif op == LOCK:
            if self.main[a] != v:
                return 2
            old, self.kept[a] = v, 0
        return self.both if ~old & v and old & ~v else self.one


class Reader:
    def __init__(self, board, khz, rst=UI, clk=UI + 1, io=0):
        self.b = board
        self.rst, self.clk, self.io = rst, clk, io
        self.quarter = round(250 * US / khz / 1000) * 1000
        board.drive(rst, 0)
        board.drive(clk, 0)

    async def wait(self, n=1):
        await Timer(self.quarter * n, "ps")

    async def pulse(self):
        """gives io shortly before clk falls, and wants a new level 2.5 us after a fall"""
        b = self.b
        b.drive(self.clk, 1)
        await self.wait(2)
        v = b.level[self.io]
        b.drive(self.clk, 0)
        fell = now()
        await Timer(2500, "ns")
        self.next = b.level[self.io]
        assert now() - b.since[self.io] > 100_000, "io moved too late"
        await Timer(self.quarter * 2 - (now() - fell), "ps")
        return v

    async def reset(self, clocks=33):
        b = self.b
        b.drive(self.rst, 1)
        await Timer(6, "us")
        b.drive(self.clk, 1)
        await Timer(10, "us")
        b.drive(self.clk, 0)
        await Timer(6, "us")
        b.drive(self.rst, 0)
        await self.wait(2)
        bits = [await self.pulse() for _ in range(clocks - 1)]
        return to_bytes(bits[:32])

    async def stop(self):
        """ends whatever a card does"""
        self.b.drive(self.rst, 1)
        await Timer(5, "us")
        self.b.drive(self.rst, 0)
        await self.wait(2)

    async def send(self, op, a=0, v=0, bits=24):
        b = self.b
        b.drive(self.clk, 1)
        await Timer(4, "us")
        b.drive(self.io, 0)
        await Timer(5, "us")
        for bit in low_first([op, a, v])[:bits]:
            b.drive(self.clk, 0)
            await self.wait()
            b.drive(self.io, None if bit else 0)
            await self.wait()
            b.drive(self.clk, 1)
            await self.wait(2)
        b.drive(self.clk, 0)
        await self.wait()
        b.drive(self.io, 0)
        await self.wait()
        b.drive(self.clk, 1)
        await Timer(4, "us")
        b.drive(self.io, None)
        await Timer(5, "us")
        b.drive(self.clk, 0)
        await self.wait(2)

    async def read(self, op, a, n):
        await self.send(op, a)
        return to_bytes([await self.pulse() for _ in range(n * 8)])

    async def change(self, op, a, v):
        """gives clk cycles until io rises"""
        await self.send(op, a, v)
        n = 0
        while not self.b.level[self.io]:
            await self.pulse()
            n += 1
        return n


@cocotb.test()
async def sle44xx_reader(dut):
    c = await fresh(dut)
    b = Board(c)
    m = Card(b)
    cocotb.start_soon(b.run())
    await c.run("sle44xx_read")
    cocotb.start_soon(m.run())
    m.one = 9                   # only a last change takes its real time

    def command(op, a, v=0, n=0):
        return [a << 8 | op, n << 8 | v]

    await c.push(0, [0, *command(READ, 0xF8, n=8), *command(READ, 0x20, n=3), *command(CODE, 0, n=4)])
    assert await c.drain(1, 19, 20000) == FIRST + m.main[0xF8:] + m.main[0x20:0x23] + [7, 0, 0, 0]
    # a change without a code ends at once, then a try, its code and tries back
    await c.push(0, command(UPDATE, 0x40, 0) + command(SAFE, 0, 3))
    await c.push(0, [x for a in (1, 2, 3) for x in command(CHECK, a, m.safe[a])])
    await c.push(0, command(SAFE, 0, 0xFF) + command(CODE, 0, n=4))
    assert await c.drain(1, 10, 20000) == [2, 9, 2, 2, 2, 9, 7, 0x12, 0x34, 0x56]
    assert m.open()
    await c.push(0, command(LOCK, 5, m.main[5]) + command(BITS, 0, n=4) + command(UPDATE, 5, 0x99))
    assert await c.drain(1, 6, 20000) == [9, 0xDF, 0xFF, 0xFF, 0xFF, 2]
    m.main[0x41] = 0x3C
    await c.push(0, command(UPDATE, 0x41, 0xC3) + command(READ, 0x41, n=1))
    assert await c.drain(1, 2, 20000) == [255, 0xC3]
    want = content(1)
    want[0x41] = 0xC3
    assert m.main == want
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(seed=[0, 1, 2])
async def pulse_at_each_look(dut, seed):
    """a pulse of 50 ns in each cycle, right where our reader may look at its data wire, changes no bit and no count"""
    c = await fresh(dut)
    b = Board(c)
    m = Card(b)
    cocotb.start_soon(b.run())
    await c.run("sle44xx_read")
    cocotb.start_soon(m.run())
    r = random.Random(seed)

    async def pulse():
        while True:
            await b.fall(m.clk)
            # clk rises 10 us after its fall and is high for 10 us
            await Timer(r.choice([10_000, 15_000]) + r.randrange(-100, 400, 10), "ns")
            c.set_uio(m.io, 1 - b.level[m.io])
            await Timer(50, "ns")
            c.set_uio(m.io, b.level[m.io])

    cocotb.start_soon(pulse())
    await c.push(0, [0, 0x20 << 8 | READ, 3 << 8, 0x40 << 8 | UPDATE, 0])
    assert await c.drain(1, 8, 20000) == FIRST + m.main[0x20:0x23] + [2]
    await c.push(0, [SAFE, 3])
    assert await c.drain(1, 1, 20000) == [124]


@cocotb.test()
async def sle44xx_no_card(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("sle44xx_read")
    await c.push(0, [0, UPDATE, 0x55])
    assert await c.drain(1, 5, 5000) == [0xFF] * 4 + [0]


@cocotb.test()
async def sle44xx_card(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    r = Reader(b, 50)
    want = content(2)
    await c.write(256, want)
    await c.run("sle44xx_card", ONE=9, BOTH=20)
    await c.write(3, [0x12, 0x34, 0x56])
    assert await r.reset() == want[:4]
    assert await r.read(READ, 0xF8, 8) == want[0xF8:]
    await r.pulse()
    assert b.level[0] == 1
    # rst ends a read half way, and a command of 11 bits does nothing
    assert await r.read(READ, 0x80, 1) == [want[0x80]]
    await r.stop()
    assert b.level[0] == 1
    await r.send(READ, 0x80, bits=11)
    assert await r.read(CODE, 0, 4) == [7, 0, 0, 0]
    await r.pulse()
    # a wrong code costs a try and changes nothing
    assert await r.change(SAFE, 0, 3) == 9
    for a, v in (1, 0x12), (2, 0x35), (3, 0x56):
        assert await r.change(CHECK, a, v) == 2
    assert await r.change(UPDATE, 0x40, 0) == 2
    assert await r.change(SAFE, 0, 0xFF) == 2
    assert await r.change(SAFE, 0, 1) == 9
    for a, v in (1, 0x12), (2, 0x34), (3, 0x56):
        assert await r.change(CHECK, a, v) == 2
    assert await r.change(SAFE, 0, 0xFF) == 9
    assert await r.read(CODE, 0, 4) == [7, 0x12, 0x34, 0x56]
    await r.pulse()
    # erase and write, only write, then a byte which can't change any more
    want[0xF9] = 0x0F
    assert await r.change(UPDATE, 0xFA, 0xAA) == 20
    assert await r.change(UPDATE, 0xF9, 0x0F) == 9
    assert await r.change(LOCK, 21, want[21] ^ 1) == 2
    assert await r.change(LOCK, 21, want[21]) == 9
    assert await r.change(UPDATE, 21, 0) == 2
    assert await r.read(BITS, 0, 4) == [0xFF, 0xFF, 0xDF, 0xFF]
    await r.pulse()
    want[0xFA] = 0xAA
    assert await c.read(256, 256) == want
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def sle44xx_card_slow(dut):
    """slowest clk for an answer, and a change at its real length"""
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.write(256, content(3))
    await c.run("sle44xx_card")
    r = Reader(b, 7)
    assert await r.reset() == FIRST
    r = Reader(b, 50)
    assert await r.change(SAFE, 0, 3) == 124
    assert (await c.status())["late"] == 0
