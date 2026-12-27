# SPDX-License-Identifier: Apache-2.0
"""outside xmega chip and programmer on a pdi port, after its xmega d manual

12 bits a frame, set at falling and read at rising pdi_clk, 10 kHz or faster, data high for 16 clocks at first
"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import fresh
from pulse import us

US = 1_000_000                  # in ps
LDS, LD, STS, ST, LDCS, REPEAT, STCS, KEY = range(0, 256, 32)
NEXT, PTR = 1 << 2, 2 << 2      # pointer modes, others use *(ptr)
NVM = [0xFF, 0x88, 0xD8, 0xCD, 0x45, 0xAB, 0x89, 0x12]
AT = 0x01002000
READ, BREAK, NOBODY = 0x100, 0x200, 0x200


def frame(v, bad=False):
    bits = [v >> i & 1 for i in range(8)]
    return [0, *bits, (sum(bits) + bad) % 2, 1, 1]


def low_first(v, n):
    return list(v.to_bytes(n, "little"))


def sample(at):
    """content of an address before anybody writes there"""
    return random.Random(at).getrandbits(8)


class Xmega:
    """pdi port with all instructions, which only drives a bit which differs from one before"""

    def __init__(self, board, clk=UO, data=0):
        self.b, self.clk, self.data = board, clk, data
        self.regs = [0, 0, 0]
        self.mem = {}
        self.ptr = self.rep = 0
        self.out = []               # bits to come, None for idle ones of a guard time
        self.bit = None             # what this port sends now
        self.got = []               # frame from a programmer so far
        self.idle = 0
        self.zeros = self.breaks = self.wrong = 0
        self.on = False
        board.pull[data] = 0
        cocotb.start_soon(self.run())
        cocotb.start_soon(self.keep())

    async def keep(self):
        """a bus keeper holds a level nobody drives"""
        while True:
            await self.b.change(self.data)
            self.b.pull[self.data] = self.b.level[self.data]
            assert not self.on or not self.b.level[self.clk], "data moved while clk is high"

    async def run(self):
        b = self.b
        await b.until(self.data, 1)
        a = now()
        await b.fall(self.clk)
        assert US <= now() - a <= 100 * US, "data goes high for 1 to 100 us first"
        for _ in range(16):
            await b.rise(self.clk)
            assert b.level[self.data], "data has to stay high for 16 clocks"
        self.on = True
        self.restart()
        while True:
            await b.change(self.clk)
            if b.level[self.clk]:
                self.rise(b.level[self.data])
            else:
                cocotb.start_soon(self.fall())

    async def fall(self):
        await Timer(25, "ns")
        self.bit = self.out.pop(0) if self.out else None
        same = self.bit is None or self.bit == self.b.level[self.data]
        self.b.drive(self.data, None if same else self.bit, "xmega")

    def rise(self, v):
        if self.bit is not None or self.out:
            assert v == (1 if self.bit is None else self.bit), "a programmer sends too"
            self.idle = 0
            return
        self.zeros = 0 if v else self.zeros + 1
        if self.zeros == 12:
            self.breaks += 1
            self.got = []
            self.restart()
        elif self.zeros < 12 and (self.got or not v):
            assert self.idle, "an idle bit has to come before a programmer sends again"
            self.got.append(v)
        self.idle += v
        if len(self.got) == 12:
            assert self.got == frame(sum(b << i for i, b in enumerate(self.got[1:9])))
            v, self.got = sum(b << i for i, b in enumerate(self.got[1:9])), []
            self.work.send(v)

    def restart(self):
        self.work = self.core()
        next(self.work)

    def say(self, data):
        self.out = [None] * max(2, 128 >> self.regs[2])
        for v in data:
            self.out += frame(v, self.wrong > 0)
            self.wrong -= self.wrong > 0

    def load(self, at, n):
        return [self.mem.get(a, sample(a)) if self.regs[0] else 0 for a in range(at, at + n)]

    def number(self, n):
        v = 0
        for i in range(n):
            v |= (yield) << 8 * i
        return v

    def core(self):
        while True:
            op = yield
            kind, mode, n = op & 0xE0, op & 0xC, (op & 3) + 1
            times = 1
            if kind in (LD, ST):
                times, self.rep = self.rep + 1, 0
            if kind == LDS:
                at = yield from self.number(mode // 4 + 1)
                self.say(self.load(at, n))
            elif kind == STS:
                at = yield from self.number(mode // 4 + 1)
                for a in range(at, at + n):
                    self.mem[a] = yield
            elif kind == LD and mode == PTR:
                self.say(low_first(self.ptr, 4)[:n])
            elif kind == ST and mode == PTR:
                self.ptr = yield from self.number(n)
            elif kind == LD:
                self.say([v for i in range(times) for v in self.load(self.ptr + (i * n if mode else 0), n)])
                self.ptr += times * n if mode else 0
            elif kind == ST:
                for _ in range(times):
                    for i in range(n):
                        self.mem[self.ptr + i] = yield
                    self.ptr += n if mode else 0
            elif kind == LDCS:
                self.say([int(self.regs[1] == 0x59) if op & 3 == 1 else self.regs[op & 3]])
            elif kind == STCS:
                self.regs[op & 3] = yield
            elif kind == REPEAT:
                self.rep = yield from self.number(n)
            else:
                key = []
                for _ in range(8):
                    key.append((yield))
                self.regs[0] = 2 if key == NVM else 0


def script():
    """words for a programmer, its answers, and what a listener names"""
    def told(name, data):
        return " ".join([name, *(f"0x{v:02x}" for v in data)])

    yield [STCS | 1, 0x59], [], ["STCS reset 0x59"]
    yield [LDCS | 1, READ | 1], [1], ["LDCS reset 0x01"]
    yield [STCS | 2, 3], [], ["STCS ctrl 0x03"]
    yield [KEY, *NVM], [], ["KEY 0x1289ab45cdd888ff"]
    yield [LDCS, READ | 1], [2], ["LDCS status 0x02"]
    v = sample(AT + 5)
    yield [LDS | 3 << 2, *low_first(AT + 5, 4), READ | 1], [v], [f"LDS 0x{AT + 5:08x} 0x{v:02x}"]
    yield [STS | 3 << 2 | 1, *low_first(AT + 0x7F, 4), 0x5A, 0xA5], [], [f"STS 0x{AT + 0x7F:08x} 0xa55a"]
    yield [LDS | 3 << 2 | 1, *low_first(AT + 0x7F, 4), READ | 2], [0x5A, 0xA5], [f"LDS 0x{AT + 0x7F:08x} 0xa55a"]
    old = [sample(a) for a in range(AT + 0x10, AT + 0x20)]
    yield [ST | PTR | 3, *low_first(AT + 0x10, 4)], [], [f"ST ptr 0x{AT + 0x10:08x}"]
    yield [REPEAT, 15, LD | NEXT, READ | 16], old, ["REPEAT 0x0f", told("LD *(ptr++)", old)]
    yield [LD | PTR | 3, READ | 4], low_first(AT + 0x20, 4), [f"LD ptr 0x{AT + 0x20:08x}"]
    new = [0, 0xFF, 0x55, 0xAA, 1, 0x80] + [random.Random(6).getrandbits(8) for _ in range(6)]
    yield [REPEAT, 11, ST | NEXT, *new], [], ["REPEAT 0x0b", told("ST *(ptr++)", new)]
    yield [ST | PTR | 3, *low_first(AT + 0x20, 4)], [], [f"ST ptr 0x{AT + 0x20:08x}"]
    yield [REPEAT, 1, LD | 1, READ | 4], [0, 0xFF] * 2, ["REPEAT 0x01", "LD *(ptr) 0xff00 0xff00"]
    wide = [f"0x{int.from_bytes(new[i:i + 4], 'little'):08x}" for i in (0, 4, 8)]
    yield [REPEAT | 1, 2, 0, LD | NEXT | 3, READ | 12], new, ["REPEAT 0x0002", " ".join(["LD *(ptr++)", *wide])]
    yield [STCS | 1, 0, LDCS | 1, READ | 1], [0], ["STCS reset 0x00", "LDCS reset 0x00"]


async def bench(dut, **defs):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    x = Xmega(b)
    await c.run("pdi_host", **defs)
    return c, b, x


@cocotb.test()
@cocotb.parametrize(half=[6, 30])
async def pdi_host(dut, half):
    c, b, x = await bench(dut, HALF=half)
    for words, want, _ in script():
        await c.push(0, words)
        await us(len(words) * 0.4 * half)       # a queue holds 16 words
        assert await c.drain(1, len(want), 5000) == want
    assert x.regs == [2, 0, 3] and x.ptr == AT + 0x2C
    assert [x.mem[AT + 0x7F + i] for i in (0, 1)] == [0x5A, 0xA5]
    assert not b.clashes and not x.breaks
    assert (await c.status())["late"] == 0


@cocotb.test()
async def pdi_host_errors(dut):
    c, _, x = await bench(dut, HALF=15)
    await c.push(0, [STCS | 2, 7])
    # wrong parity from a chip, then none who answers
    x.regs[1], x.wrong = 0x59, 1
    await c.push(0, [LDCS | 1, READ | 1, LDCS | 1, READ | 1, READ | 1])
    assert await c.drain(1, 3, 5000) == [0x101, 1, NOBODY]
    # a break ends an instruction half way
    await c.push(0, [LDS | 3 << 2, 1, 2, BREAK, LDCS | 2, READ | 1])
    assert await c.drain(1, 1, 5000) == [7]
    assert x.breaks == 1


class Programmer:
    """programmer with a clock of its own and no idle bits between bytes"""

    def __init__(self, board, period, clk=UI, data=0):
        self.b, self.clk, self.data = board, clk, data
        self.half = period // 2
        self.on = False
        self.idle = 0               # idle bits before last answer

    async def clock(self):
        while self.on:
            for v in 0, 1:
                self.b.drive(self.clk, v)
                await Timer(self.half, "ps")

    async def enable(self, clocks=16):
        self.b.drive(self.data, 1)
        await us(5)
        self.on = True
        cocotb.start_soon(self.clock())
        for _ in range(clocks):
            await self.b.rise(self.clk)

    async def put(self, *bits):
        for v in bits:
            await self.b.fall(self.clk)
            self.b.drive(self.data, v)

    async def get(self):
        await self.b.rise(self.clk)
        return self.b.level[self.data]

    async def send(self, *data, bad=False):
        for v in data:
            await self.put(*frame(v, bad))

    async def read(self, n, *data):
        """n bytes after an instruction, None if nothing comes"""
        await self.send(*data)
        await self.put(None)
        out, self.idle = [], None
        while len(out) < n:
            idle = 0
            while await self.get():
                idle += 1
                if idle > 200:
                    await self.put(1)
                    return None
            bits = [0] + [await self.get() for _ in range(11)]
            out.append(sum(b << i for i, b in enumerate(bits[1:9])))
            assert bits == frame(out[-1]), f"bad frame {bits}"
            self.idle = idle if self.idle is None else self.idle
        await self.put(1)           # one idle bit before next instruction
        return out


async def port(dut, period):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    p = Programmer(b, period)
    old = [sample(AT + i) for i in range(256)]
    await c.write(256, old)
    await c.run("pdi_target")
    return c, b, p, old


@cocotb.test()
@cocotb.parametrize(period=[200_000, 1_000_000])
async def pdi_target(dut, period):
    c, b, p, old = await port(dut, period)
    await p.enable()
    assert await p.read(1, LDCS) == [0] and 128 <= p.idle <= 150
    await p.send(STCS | 2, 7)
    assert await p.read(1, LDCS | 2) == [7] and 2 <= p.idle <= 20
    # one wrong bit in a key, then a right one
    await p.send(KEY, *NVM[:-1], NVM[-1] ^ 0x10)
    assert await p.read(1, LDCS) == [0]
    await p.send(KEY, *NVM)
    assert await p.read(1, LDCS) == [2]
    for words, want, _ in list(script())[5:]:
        n = [w & 255 for w in words if w >= READ]
        if not n:
            await p.send(*words)
            continue
        assert await p.read(n[0], *[w for w in words if w < READ]) == want
    new = [0, 0xFF, 0x55, 0xAA, 1, 0x80] + [random.Random(6).getrandbits(8) for _ in range(6)]
    old[0x20:0x2C], old[0x7F:0x81] = new, [0x5A, 0xA5]
    assert await c.read(256, 256) == old
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def pdi_target_errors(dut):
    c, _, p, old = await port(dut, 500_000)
    # 15 clocks are too few
    await p.enable(15)
    p.on = False
    await us(150)
    await p.enable()
    await p.send(STCS | 2, 7, KEY, *NVM)
    assert await p.read(1, LDCS) == [2]
    # wrong parity shuts this port until a break
    await p.send(LDCS | 2, bad=True)
    assert await p.read(1, LDCS | 2) is None
    await p.put(*[0] * 12, 1)
    assert await p.read(1, LDCS | 2) == [7]
    # a break ends an instruction half way
    await p.send(LDS | 3 << 2, 0, 0)
    await p.put(*[0] * 14, 1)
    assert await p.read(1, LDS, 9) == old[9:10]
    # a first break cuts into an answer, and a second one ends all
    await p.send(REPEAT, 200, LD | NEXT)
    await p.put(None)
    for _ in range(30):
        await p.get()
    await p.put(*[0] * 12, 1, 1, *[0] * 12, 1)
    assert await p.read(1, LDCS | 2) == [7]
    # no clock for 100 us turns this port off
    p.on = False
    await us(150)
    await p.enable()
    assert await p.read(1, LDCS) == [0] and p.idle >= 128


@cocotb.test()
async def pdi_target_slow(dut):
    # 12 kHz, a bit above its limit of 10
    c, _, p, _ = await port(dut, 83_000_000)
    await p.enable()
    await p.send(STCS | 2, 7)
    assert await p.read(1, LDCS | 2) == [7]
