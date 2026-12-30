# SPDX-License-Identifier: Apache-2.0
"""outside ends of a two wire jtag link in format oscan1, after ieee 1149.7

tmsc is set while tckc is low and read as tckc rises, and a keeper holds tmsc when nobody drives
tmsc moving while tckc is high is an escape, 4 or 5 times to leave, 6 or 7 to pick a chip, more for a reset
"""

import random

import cocotb
from cocotb.triggers import First, Timer

import jtag
from board import UI, UO, Board
from chip import CLK_PS, fresh
from pulse import us

IR, WAKE = 0x4000, 0x8000
CODE = 0x08C                    # online with 1100, oscan1 with 1000, check of 0000, low bits first
CHECK = 0x400                   # some sources give a check of 0100
IDCODE = 0x1E200A6D
SHIFT = "shdr", "shir"


def new_tap(b):
    """like a risc-v debug port, 5 bit instructions and a register of 41 bits"""
    return jtag.Tap(b, 5, IDCODE, id_op=1, data_op=0x11, data_len=41)


async def keep(b, wire):
    while True:
        await b.change(wire)
        b.pull[wire] = b.level[wire]


class Target:
    """chip with a tap behind two wires"""

    def __init__(self, board, tckc=UO, tmsc=0):
        self.b, self.tckc, self.tmsc = board, tckc, tmsc
        self.tap = new_tap(board)
        self.online = False
        self.code = None            # bits after a chip was picked
        self.edges = 0
        self.phase = 0
        self.resets = 0
        cocotb.start_soon(keep(board, tmsc))
        cocotb.start_soon(self.run())

    async def run(self):
        b = self.b
        clk, v = b.level[self.tckc], b.level[self.tmsc]
        while True:
            await First(b.moved[self.tckc].wait(), b.moved[self.tmsc].wait())
            was, now = (clk, v), (b.level[self.tckc], b.level[self.tmsc])
            clk, v = now
            if clk and not was[0]:
                b.still(self.tmsc, 20)
                self.rise(v)
            elif was[0] and not clk:
                self.fall()
            elif clk and v != was[1]:
                self.edges += 1

    def fall(self):
        n, self.edges = self.edges, 0
        assert n in (0, 6, 7) or n >= 8, f"tmsc moved {n} times while tckc is high"
        if n:
            self.online = False
            self.code = [] if n < 8 else None
            self.resets += n >= 8
        elif self.online and self.phase == 2:
            cocotb.start_soon(self.answer())

    async def answer(self):
        await Timer(20, "ns")
        self.b.drive(self.tmsc, self.tap.sh & 1 if self.tap.state in SHIFT else 1, "tap")

    def rise(self, v):
        if self.code is not None:
            self.code.append(v)
            if len(self.code) == 12:
                self.online = sum(x << i for i, x in enumerate(self.code)) == CODE
                self.code, self.phase = None, 0
        elif self.online:
            if self.phase == 0:
                self.tdi = 1 - v
            elif self.phase == 1:
                self.tms = v
            else:
                self.b.drive(self.tmsc, None, "tap")
                self.tap.step(self.tms, self.tdi)
            self.phase = (self.phase + 1) % 3


async def scan(c, n, v=0, ir=0):
    k = (n + 15) // 16
    await c.push(0, [n | ir] + [v >> 16 * i & 0xFFFF for i in range(k)])
    return sum(w << 16 * i for i, w in enumerate(await c.drain(1, k)))


def scans():
    """scans of a host as kind, bits, value sent and value read"""
    a, z = random.Random(7).getrandbits(41), (1 << 41) - 1
    yield 0, 32, 0, IDCODE
    yield IR, 5, 0x1F, 1
    yield 0, 18, 0x2BEEF, 0x2BEEF << 1 & 0x3FFFF
    yield 0, 1, 1, 0
    yield IR, 5, 0x11, 1
    yield 0, 41, a, 0
    yield 0, 41, z, a
    yield 0, 41, 0, z
    yield 0, 48, 0x55 << 41, 0
    yield IR, 5, 1, 1
    yield 0, 64, 0x123456789ABCDEF0, IDCODE | 0x9ABCDEF0 << 32


@cocotb.test()
@cocotb.parametrize(half=[10, 60])
async def cjtag_host(dut, half):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    t = Target(b)
    lasts = []
    cocotb.start_soon(b.phases(UO, lasts))
    await c.run("cjtag_host", HALF=half)
    await c.push(0, [WAKE])
    for kind, n, v, want in scans():
        assert await scan(c, n, v, kind) == want, (kind, n, v)
    await us(20)                # bits read come just before a scan ends
    assert t.tap.state == "idle" and t.tap.data == 0x55 << 34
    # once more while a chip is online
    await c.push(0, [WAKE])
    assert await scan(c, 32) == IDCODE
    assert t.resets == 2 and not b.clashes
    assert min(lasts) >= half * CLK_PS, "tckc moves too soon"
    assert (await c.status())["late"] == 0


class Host(jtag.Controller):
    """sends each tck cycle as inverse of tdi, tms, then a turn for tdo"""

    def __init__(self, board, mhz, tckc=UI, tmsc=0):
        self.b, self.tckc, self.tmsc = board, tckc, tmsc
        self.half = round(500_000 / mhz)
        board.drive(tckc, 0)
        cocotb.start_soon(keep(board, tmsc))

    async def wait(self):
        await Timer(self.half, "ps")

    async def pulse(self, v):
        """one tckc cycle, gives level of tmsc at its rising edge"""
        self.b.drive(self.tckc, 0)
        await Timer(5, "ns")
        self.b.drive(self.tmsc, v)
        await Timer(self.half - 5000, "ps")
        got = self.b.level[self.tmsc]
        self.b.drive(self.tckc, 1)
        await self.wait()
        return got

    async def clock(self, tms, tdi=1):
        await self.pulse(1 - tdi)
        await self.pulse(tms)
        return await self.pulse(None)

    async def escape(self, n):
        await self.pulse(0)
        for i in range(n):
            self.b.drive(self.tmsc, 1 - i % 2)
            await self.wait()

    async def pick(self, code=CODE):
        await self.escape(6)
        for i in range(12):
            await self.pulse(code >> i & 1)


class Tap:
    """four wire tap behind our front"""

    def __init__(self, board):
        self.b = board
        self.tap = new_tap(board)
        self.count = 0
        cocotb.start_soon(self.run())

    async def run(self):
        b = self.b
        while True:
            await b.rise(UO)
            b.still(UO + 1, 50)
            b.still(UO + 2, 50)
            self.count += 1
            self.tap.step(b.level[UO + 1], b.level[UO + 2])
            await b.fall(UO)
            await Timer(15, "ns")
            b.drive(UI + 1, self.tap.sh & 1 if self.tap.state in SHIFT else None, "tap")


@cocotb.test()
@cocotb.parametrize(mhz=[1, 3])
async def cjtag_tap(dut, mhz):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    h = Host(b, mhz)
    await c.run("cjtag_tap")
    t = Tap(b)
    # nothing gets through before a right code
    for code in None, CODE ^ 1, CODE ^ 0x80, 0:
        if code is not None:
            await h.pick(code)
        for v in 1, 1, 1, 1, 1, 0:
            await h.pulse(v)
    assert t.count == 0
    await h.escape(10)
    for _ in range(3):
        await h.pulse(0)
    await h.pick()
    await h.reset()
    assert t.count == 6 and t.tap.state == "idle"
    for kind, n, v, want in scans():
        assert await (h.ir if kind else h.dr)(v, n) == want, (kind, n, v)
    if mhz > 1:
        # a pause inside a scan, where an outside decoder counts one bit too many
        a = random.Random(8).getrandbits(41)
        await h.ir(0x11, 5)
        await h.moves([1, 0, 0])
        await h.shift(a & 0xFFFFF, 20)
        await h.moves([0, 0, 1, 0])
        await h.shift(a >> 20, 21)
        await h.moves([1, 0])
        assert t.tap.data == a
    # 4 edges end a link, 10 as well
    for n in 4, 10:
        await h.escape(n)
        before = t.count
        for v in 1, 1, 1, 1, 1, 0:
            await h.pulse(v)
        assert t.count == before
        await h.pick(CODE | CHECK)
        await h.reset()
        assert await h.dr(0, 32) == IDCODE
    assert not b.clashes
    assert (await c.status())["late"] == 0
