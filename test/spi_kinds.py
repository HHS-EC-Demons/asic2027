# SPDX-License-Identifier: Apache-2.0
"""outside spi parts, a display, a sensor, a shift register link, a quad flash and a low bit first part"""

import cocotb
from cocotb.triggers import First, Timer

from board import now


class Over(Exception):
    """select rose"""


class Part:
    """waits for sck edges while selected, and measures them"""

    low = high = 0              # shortest halves of sck in ns
    before = after = 0          # setup and hold of data in ns

    def __init__(self, board, cs, sck, data):
        self.b, self.cs, self.sck, self.data = board, cs, sck, data
        self.edge = 0
        self.up = 0
        self.rises = 0
        self.fastest = 10**12   # shortest period in ps

    async def run(self):
        while True:
            await self.b.fall(self.cs)
            self.edge, self.up, self.rises = now(), 0, 0
            try:
                await self.frame()
                await self.b.rise(self.cs)
            except Over:
                pass
            self.let_go()
            self.end()

    def let_go(self):
        self.b.drive(self.data, None, "part")

    def end(self):
        pass

    async def to(self, v):
        b = self.b
        while True:
            await First(b.moved[self.sck].wait(), b.moved[self.cs].wait())
            if b.level[self.cs]:
                raise Over
            if b.since[self.sck] == now():
                break
        t = now() - self.edge
        self.edge = now()
        if self.rises:
            assert t >= (self.low if b.level[self.sck] else self.high) * 1000, "sck is too fast"
        if b.level[self.sck]:
            if self.rises:
                self.fastest = min(self.fastest, now() - self.up)
            self.up = now()
            self.rises += 1
        if b.level[self.sck] != v:
            await self.to(v)

    async def take(self, wires):
        """levels at a rising sck, with setup before and hold after"""
        b = self.b
        await self.to(1)
        at = now()
        got = [b.level[w] for w in wires]
        for w in wires:
            assert at - b.since[w] >= self.before * 1000, "data moved too close before sck"
        cocotb.start_soon(self.hold(wires, at))
        return got

    async def hold(self, wires, at):
        await Timer(self.after, "ns")
        for w in wires:
            assert self.b.since[w] <= at, "data moved too close after sck"

    async def byte(self, n=8):
        v = 0
        for _ in range(n):
            v = v << 1 | (await self.take([self.data]))[0]
        return v


class Display(Part):
    """9 bit words, 66 ns a clock to write and 150 ns to read, answers within 50 ns"""

    low = high = 15
    before = after = 10
    ident = {0xDA: 0x7C, 0xDB: 0x89, 0xDC: 0xF0}

    def __init__(self, board, cs, sck, data):
        super().__init__(board, cs, sck, data)
        self.words = []

    async def frame(self):
        assert self.b.level[self.sck] == 0
        while True:
            v = await self.byte(9)
            self.words.append((v >> 8, v & 255))
            if v in self.ident:
                await self.reply(self.ident[v])

    async def reply(self, v):
        self.low = self.high = 60
        for i in reversed(range(8)):
            await self.to(0)
            await Timer(10, "ns")
            self.let_go()
            await Timer(40, "ns")
            assert not int(self.b.chip.dut.uio_oe.value) >> self.data & 1
            self.b.drive(self.data, v >> i & 1, "part")
            await self.to(1)

    def end(self):
        self.low = self.high = 15


class Sensor(Part):
    """registers over 3 wires in mode 3, 200 ns a clock, first byte is read, many, and 6 address bits"""

    low = high = 80
    before = after = 5

    def __init__(self, board, cs, sck, data):
        super().__init__(board, cs, sck, data)
        self.reg = [0xE5] + [(i * 29 + 7) & 255 for i in range(1, 64)]
        self.off = -10**9

    async def frame(self):
        b = self.b
        assert b.level[self.sck] == 1, "sck must idle high"
        assert now() - self.off >= 150_000, "select was high for under 150 ns"
        head = await self.byte()
        at = head & 63
        while True:
            if head & 128:
                for i in reversed(range(8)):
                    await self.to(0)
                    await Timer(40, "ns")
                    assert not int(b.chip.dut.uio_oe.value) >> self.data & 1
                    b.drive(self.data, self.reg[at] >> i & 1, "part")
                    await self.to(1)
            else:
                self.reg[at] = await self.byte()
            if head & 64:
                at = (at + 1) & 63

    def end(self):
        assert now() - self.edge >= 5000, "select rose too soon after sck"
        self.off = now()


class Link(Part):
    """16 bit shift register, a bit moves on 20 ns after sck falls"""

    before = after = 10

    def __init__(self, board, cs, sck, data, out):
        super().__init__(board, cs, sck, data)
        self.out = out
        self.shift = 0
        self.latched = []
        board.drive(out, 0, "part")

    async def frame(self):
        while True:
            self.b.drive(self.out, self.shift >> 15, "part")
            bit = (await self.take([self.data]))[0]
            self.shift = (self.shift << 1 | bit) & 0xFFFF
            await self.to(0)
            await Timer(20, "ns")

    def let_go(self):
        self.latched.append(self.shift)


class LowFirst(Part):
    """echoes each byte one byte later, low bit first, any mode"""

    before = after = 20

    def __init__(self, board, cs, sck, data, out, mode):
        super().__init__(board, cs, sck, data)
        self.out, self.mode = out, mode
        self.got = []

    def let_go(self):
        self.b.drive(self.out, None, "part")

    async def frame(self):
        b = self.b
        pol, pha = self.mode >> 1, self.mode & 1
        assert b.level[self.sck] == pol
        out = 0x5A
        while True:
            v = 0
            for i in range(8):
                if pha:
                    await self.to(1 - pol)
                await Timer(30, "ns")
                b.drive(self.out, out >> i & 1, "part")
                await self.to(pol if pha else 1 - pol)
                b.still(self.data, self.before)
                v |= b.level[self.data] << i
                if i == 7:
                    self.got.append(v)
                    out = v
                if not pha:
                    await self.to(pol)


class QuadFlash(Part):
    """serial flash with dual and quad commands, wires are io0 to io3"""

    low = high = 4.5
    before, after = 2, 3

    def __init__(self, board, cs, sck, io, data):
        super().__init__(board, cs, sck, io[0])
        self.io = io
        self.mem = list(data)
        self.enabled = False
        self.writes = 0

    def let_go(self):
        for w in self.io:
            self.b.drive(w, None, "part")

    async def number(self, bits, lanes):
        v = 0
        for _ in range(bits // lanes):
            for w in reversed(await self.take(self.io[:lanes])):
                v = v << 1 | w
        return v

    async def give(self, at, lanes):
        b = self.b
        while True:
            for i in reversed(range(0, 8, lanes)):
                await self.to(0)
                await Timer(7, "ns")
                oe = int(b.chip.dut.uio_oe.value)
                for k, w in enumerate(self.io[:lanes]):
                    assert not oe >> w & 1, "chip still drives a data wire"
                    b.drive(w, self.mem[at & 255] >> (i + k) & 1, "part")
                await self.to(1)
            at += 1

    async def frame(self):
        cmd = await self.number(8, 1)
        if cmd == 0x06:
            self.enabled = True
        elif cmd in (0x3B, 0x6B):
            at = await self.number(24, 1)
            for _ in range(8):
                await self.to(1)
            await self.give(at, 2 if cmd == 0x3B else 4)
        elif cmd == 0xEB:
            at = await self.number(24, 4)
            await self.number(8, 4)
            for _ in range(4):
                await self.to(1)
            await self.give(at, 4)
        elif cmd == 0x38:
            at = await self.number(24, 4)
            assert self.enabled, "write without enable"
            self.enabled = False
            self.writes += 1
            while True:
                self.mem[at & 255] = await self.number(8, 4)
                at += 1
        else:
            raise AssertionError(f"unknown command {cmd:02x}")
