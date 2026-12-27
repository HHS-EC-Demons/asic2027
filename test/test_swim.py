# SPDX-License-Identifier: Apache-2.0
"""outside stm8 and debug probe on a swim wire, times from st manual um0470

a bit takes 22 clocks of 125 ns with 2 low for a 1 and 20 low for a 0, or 10 clocks with 2 or 8 low at high speed
"""

import random

import cocotb
from cocotb.triggers import Timer, with_timeout

from board import UO, Board, now
from chip import fresh
from pulse import collect, us

RESET, READ, WRITE = 0, 1, 2
WAKE, AGAIN, SLOW, FAST, HOLD, FREE = 0x100, 0x200, 0x400, 0x401, 0x800, 0x801
OK, REFUSED, SILENT = 0x100, 0x101, 0x102
CSR = 0x7F80
EDGES = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80]


def order(op, at, n, data=()):
    return [op, n, at >> 16, at >> 8 & 255, at & 255, *data]


def high_first(v, n):
    return [v >> i & 1 for i in reversed(range(n))]


class Cut(Exception):
    """a wire stayed low for more than 64 clocks"""


class End:
    """one end of a wire with a clock of its own, rate 1.05 is 5% fast"""

    def __init__(self, board, rate=1.0, wire=0):
        self.b, self.w, self.t = board, wire, 125_000 / rate
        self.fast = False
        self.start = 0              # of last bit

    def pull(self, on):
        self.b.drive(self.w, 0 if on else None, "end")

    async def low(self, clocks):
        self.pull(True)
        await Timer(round(clocks * self.t), "ps")
        self.pull(False)

    async def slot(self):
        """end of last bit"""
        left = self.start + round((10 if self.fast else 22) * self.t) - now()
        if left > 0:
            await Timer(left, "ps")

    async def put(self, v):
        await self.slot()
        self.start = now()
        await self.low(2 if v else 8 if self.fast else 20)

    async def bit(self):
        """a bit from our chip, which has an exact clock"""
        await self.b.fall(self.w)
        slot = 10 if self.fast else 22
        assert now() - self.start >= 0.94 * slot * self.t, "too soon after a bit"
        self.start = now()
        await self.b.rise(self.w)
        n = (now() - self.start) / 125_000
        if n > 64:
            raise Cut
        zero = 8 if self.fast else 20
        assert abs(n - 2) < 0.1 or abs(n - zero) < 0.1, f"low for {n} clocks"
        return int(n < 3)


class Port(End):
    """stm8 with 256 bytes at 0x8000"""

    def __init__(self, board, rate=1.0):
        super().__init__(board, rate)
        self.mem = content()
        self.csr = 0
        self.resets = 0
        self.no = 0                 # how many frames to refuse, like while a byte is written
        self.spoil = 0              # how many bytes to send with wrong parity
        self.marks = []             # times of an enter sequence
        cocotb.start_soon(self.run())

    async def run(self):
        for _ in range(9):
            for v in 0, 1:
                await self.b.to(self.w, v)
                self.marks.append(now() / 1e6)
        while True:
            self.fast = False
            self.csr &= 0xEF
            await us(5)
            await self.low(128)
            try:
                while True:
                    await self.command()
                    self.fast = bool(self.csr & 0x10)
            except Cut:
                pass

    async def command(self):
        op = await self.take(3)
        if op == RESET:
            self.resets += 1
            return
        n = await self.take(8)
        at = [await self.take(8) for _ in range(3)]
        at = at[0] << 16 | at[1] << 8 | at[2]
        for a in range(at, at + n):
            if op == READ:
                await self.give(self.csr if a == CSR else self.mem[a - 0x8000] if self.csr & 0x20 else 0)
            else:
                v = await self.take(8)
                if a == CSR:
                    self.csr = v
                elif self.csr & 0x20:
                    self.mem[a - 0x8000] = v

    async def take(self, n):
        while True:
            bits = [await self.bit() for _ in range(n + 2)]
            assert bits[0] == 0 and sum(bits) % 2 == 0, f"bad frame {bits}"
            if not self.no:
                await self.put(1)
                return sum(b << i for i, b in enumerate(reversed(bits[1:-1])))
            self.no -= 1
            await self.put(0)

    async def give(self, v):
        bits = high_first(v, 8)
        while True:
            bad = self.spoil > 0
            self.spoil -= bad
            for b in [1, *bits, (sum(bits) + bad) % 2]:
                await self.put(b)
            assert await self.bit() == (not bad)
            if not bad:
                return


async def bench(dut, rate=1.0, port=True, **defs):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    p = Port(b, rate) if port else None
    await c.run("swim_host", **defs)
    return c, b, p


async def ask(c, words, n):
    for k in range(0, len(words), 8):
        await c.push(0, words[k:k + 8])
        await us(1 if k + 8 >= len(words) else 250)
    return await collect(c, 1, n, every=20, limit=8000)


def content():
    r = random.Random(3)
    return EDGES + [r.getrandbits(8) for _ in range(250)]


def said(v, *more, no=0):
    """what a listener names for a frame which got no nacks first"""
    return [f"0x{v:02x}", "nack"] * no + [f"0x{v:02x}", "ack", *more]


def names(op, at, data, no=0):
    out = said(op, "read on-the-fly" if op == READ else "write on-the-fly")
    out += said(len(data), f"byte count 0x{len(data):02x}")
    out += said(at >> 16) + said(at >> 8 & 255) + said(at & 255, f"address 0x{at:06x}")
    for i, v in enumerate(data):
        out += said(v, f"0x{v:02x}", no=no if i == 0 else 0)
    return out


def script():
    """words for a host, its answers, frames to refuse, bytes to spoil, and names for all of this"""
    old, new = content(), [0, 0xFF] + [random.Random(4).getrandbits(8) for _ in range(9)]
    yield order(WRITE, CSR, 1, [0xA0]), [OK], 0, 0, names(WRITE, CSR, [0xA0])
    yield [RESET], [OK], 0, 0, said(0, "system reset")
    yield order(READ, CSR, 1), [0xA0, OK], 0, 0, names(READ, CSR, [0xA0])
    yield order(READ, 0x8000, 12), [*old[:12], OK], 0, 1, names(READ, 0x8000, old[:12], 1)
    yield order(WRITE, 0x8080, 11, new), [OK], 0, 0, names(WRITE, 0x8080, new)
    yield order(WRITE, CSR, 1, [0xB0]), [OK], 0, 0, names(WRITE, CSR, [0xB0])
    yield [FAST], [], 0, 0, []
    yield order(READ, 0x8080, 11), [*new, OK], 0, 2, names(READ, 0x8080, new, 2)
    data = [0x0F, 0xF0]
    yield order(WRITE, 0x80FE, 2, data), [OK], 3, 0, ["0x02", "nack"] * 3 + names(WRITE, 0x80FE, data)
    data = [old[0xFD], *data]
    yield order(READ, 0x80FD, 3), [*data, OK], 0, 0, names(READ, 0x80FD, data)


def heard():
    """all names for swim_host, where any low pulse of 7 to 35 us counts as a sync pulse"""
    sync = "synchronization frame"
    said = [x for s in script() for x in s[4]]
    return [sync, "enter sequence", sync, *said, sync, sync, *names(READ, CSR, [0xA0])]


@cocotb.test()
@cocotb.parametrize(rate=[1.05, 0.95])
async def swim_host(dut, rate):
    # wakes a port 5 times faster than a real one
    c, b, p = await bench(dut, rate, HALF=6000)
    await c.push(0, [HOLD])
    (n,) = await ask(c, [WAKE], 1)
    assert abs(n - 960 / rate) <= 2
    assert b.level[UO] == 0
    for words, want, no, bad, _ in script():
        p.no, p.spoil = no, bad
        assert await ask(c, words, len(want)) == want
    await c.push(0, [FREE])
    (n,) = await ask(c, [AGAIN, SLOW], 1)
    assert abs(n - 960 / rate) <= 2 and not p.fast
    assert await ask(c, order(READ, CSR, 1), 2) == [0xA0, OK]
    assert p.resets == 1 and b.level[UO] == 1
    assert (await c.status())["late"] == 0


@cocotb.test()
async def swim_host_refused(dut):
    c, _, p = await bench(dut, HALF=6000, TRIES=5)
    await ask(c, [WAKE], 1)
    p.no = 6
    assert await ask(c, order(WRITE, CSR, 1, [0xA0]), 1) == [REFUSED]
    p.no = 0
    # rest of this order gets dropped
    assert len(await ask(c, [AGAIN], 1)) == 1
    assert await ask(c, order(READ, CSR, 1), 2) == [0, OK]


@cocotb.test()
async def swim_host_alone(dut):
    # no chip on this wire, with an enter sequence at real speed
    c, b, _ = await bench(dut, port=False)
    marks = []

    async def listen():
        while True:
            await b.change(0)
            marks.append(now() / 1e6)
    cocotb.start_soon(listen())
    assert await ask(c, [WAKE], 1) == [SILENT]
    assert await ask(c, [READ, 1, 0, 0, 0, AGAIN], 1) == [SILENT]
    gaps = [b - a for a, b in zip(marks, marks[1:])]
    for gap, want in zip(gaps, [16] + [500] * 8 + [250] * 8):
        assert abs(gap - want) <= 0.002 * want, gaps


class Probe(End):
    """debug probe which starts each bit as soon as allowed"""

    async def wake(self, ms, kinds="11112222"):
        """periods of 1 / kind ms"""
        await self.low(128)
        for k in map(int, kinds):
            half = 500_000 / k * ms * self.t / 125_000
            await Timer(round(half), "ns")
            self.pull(True)
            await Timer(round(half), "ns")
            self.pull(False)

    async def sync(self):
        """clocks of a low pulse from this port"""
        await with_timeout(self.b.fall(self.w), 100, "us")
        a = now()
        await self.b.rise(self.w)
        n = (now() - a) / 125_000
        self.start = 0
        await us(0.3)
        return n

    async def say(self, v, n=8, bad=0):
        """answer to n bits"""
        bits = high_first(v, n)
        for b in [0, *bits, (sum(bits) + bad) % 2]:
            await self.put(b)
        return await with_timeout(self.bit(), 50, "us")

    async def hear(self, no=0):
        for k in range(no + 1):
            bits = [await with_timeout(self.bit(), 50, "us") for _ in range(10)]
            assert bits[0] == 1 and sum(bits[1:]) % 2 == 0, f"bad frame {bits}"
            await self.put(k == no)
        return sum(b << i for i, b in enumerate(reversed(bits[1:-1])))

    async def order(self, op, at, n):
        assert await self.say(op, 3)
        for v in n, at >> 16, at >> 8 & 255, at & 255:
            assert await self.say(v)

    async def write(self, at, data):
        await self.order(WRITE, at, len(data))
        for v in data:
            assert await self.say(v)

    async def read(self, at, n, no=0):
        await self.order(READ, at, n)
        return [await self.hear(no) for _ in range(n)]

    async def speed(self, fast):
        await self.write(CSR, [0xB0 if fast else 0xA0])
        await self.slot()
        self.fast = fast
        await us(2)


async def board(dut, rate, **defs):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.write(256 + 0x10, [0, 0])
    await c.run("swim_port", **defs)
    return c, Probe(b, rate)


@cocotb.test()
@cocotb.parametrize(rate=[1.05, 0.95])
async def swim_port(dut, rate):
    # woken 5 times faster than a real one
    c, p = await board(dut, rate, PERIOD=12000)
    new = EDGES + [random.Random(5).getrandbits(8) for _ in range(6)]
    await p.wake(0.2)
    assert abs(await p.sync() - 128) < 0.1
    assert await c.pull(1) == [1]
    # memory stays shut until swim_csr opens this
    await p.write(0x10, [1, 2, 3])
    assert await p.read(0x10, 2) == [0, 0]
    await p.write(CSR, [0xA0])
    assert await p.read(CSR, 1) == [0xA0]
    assert await p.read(0x10, 2) == [0, 0]
    await p.write(0x20, new)
    assert await p.read(0x20, 12, no=1) == new
    assert await c.read(256 + 0x20, 12) == new
    # wrong parity in an order and in a byte
    assert not await p.say(READ, 3, bad=1)
    await p.order(WRITE, 0x21, 2)
    assert not await p.say(0x5A, bad=1)
    assert await p.say(0xA5) and await p.say(0x3C)
    await p.speed(True)
    await p.write(0xFE, [7, 8, 9])
    assert await p.read(0xFE, 3, no=1) == [7, 8, 0]
    assert await p.read(0x20, 4) == [0, 0xA5, 0x3C, 0xAA]
    assert await p.say(RESET, 3)
    assert await c.pull(1) == [2]
    # low for 128 clocks brings low speed back
    await p.slot()
    await us(1)
    await p.low(128)
    p.fast = False
    assert abs(await p.sync() - 128) < 0.1
    assert await p.read(CSR, 1) == [0xA0]
    await p.speed(True)
    assert await p.read(0x22, 1) == [0x3C]
    await p.speed(False)
    assert await p.read(0x21, 1) == [0xA5]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def swim_port_asleep(dut):
    # sequences with a wrong pulse, then a right one
    c, p = await board(dut, 1.0, PERIOD=12000)
    for kinds in "11111222", "11122222", "1111222":
        await p.wake(0.2, kinds)
        await us(40)
        assert p.b.level[0] == 1 and await c.pull(1) == [None]
    await p.wake(0.2)
    assert abs(await p.sync() - 128) < 0.1
    assert await p.read(CSR, 1) == [0]


@cocotb.test()
async def swim_port_wake(dut):
    # real speed, 5% off
    c, p = await board(dut, 1.05)
    await p.wake(1)
    assert abs(await p.sync() - 128) < 0.1
    await p.write(CSR, [0xA0])
    await p.write(0x80, [0x96])
    assert await p.read(0x80, 1) == [0x96]
