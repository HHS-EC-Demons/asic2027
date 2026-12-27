# SPDX-License-Identifier: Apache-2.0
"""outside scan head and its controller, 20 bits a frame, sync low on last one, data moves on a rising clk"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import CLK_PS, fresh

MIDDLE = 0x8000, 0x8000


def odd(v):
    return bin(v).count("1") & 1


def frame(pos, kind=1):
    v = kind << 16 | pos
    return v << 1 | odd(v)


def points(seed, n):
    r = random.Random(seed)
    return [(0, 0xFFFF), (0xFFFF, 0), (0x8000, 0x7FFF), (0x5555, 0xAAAA)] + [
        (r.getrandbits(16), r.getrandbits(16)) for _ in range(n)]


class Head:
    """reads both axes at a falling clk and wants steady data for 100 ns around"""

    def __init__(self, board, clk=0, sync=1, axes=(2, 3)):
        self.b = board
        self.clk, self.sync, self.axes = clk, sync, axes
        self.frames = []            # x and y of each
        self.slowest, self.fastest = 0, 10**12

    async def run(self):
        b = self.b
        await b.rise(self.sync)
        await b.fall(self.sync)
        await b.fall(self.clk)
        last = now()
        while True:
            words = [0, 0]
            for i in range(20):
                await b.fall(self.clk)
                self.slowest = max(self.slowest, now() - last)
                self.fastest = min(self.fastest, now() - last)
                last = now()
                for w in (self.sync, *self.axes):
                    b.still(w, 100)
                assert b.level[self.sync] == (i < 19), f"sync at bit {i + 1}"
                words = [v << 1 | b.level[w] for v, w in zip(words, self.axes)]
                await Timer(100, "ns")
                assert all(b.since[w] <= last for w in (self.sync, *self.axes)), "data moved too soon"
            for v in words:
                assert v >> 17 == 1 and not odd(v), f"frame {v:05x}"
            self.frames.append(tuple(v >> 1 & 0xFFFF for v in words))


class Sender:
    """clk never stops while frames follow each other, and status is read at a falling clk"""

    def __init__(self, board, khz, clk=UI, sync=UI + 1, axes=(UI + 2, UI + 3), status=UO):
        self.b = board
        self.clk, self.sync, self.axes, self.status = clk, sync, axes, status
        self.half = round(500_000_000 / khz)
        self.answers = []
        for w in (clk, sync, *axes):
            board.drive(w, 0)

    async def frame(self, x, y, bits=20):
        b, got = self.b, 0
        for i in reversed(range(bits)):
            b.drive(self.clk, 1)
            b.drive(self.sync, int(i > 0))
            for w, v in zip(self.axes, (x, y)):
                b.drive(w, v >> i & 1)
            await Timer(self.half, "ps")
            b.still(self.status, 100)
            got = got << 1 | b.level[self.status]
            b.drive(self.clk, 0)
            await Timer(self.half, "ps")
        self.answers.append(got)


@cocotb.test()
@cocotb.parametrize(half=[15, 30])
async def xy2_100_sender(dut, half):
    c = await fresh(dut)
    b = Board(c)
    h = Head(b)
    cocotb.start_soon(b.run())
    cocotb.start_soon(h.run())
    await c.run("xy2_100_tx", HALF=half)
    want = points(half, 12)
    for part in (want[:8], want[8:]):
        await c.push(0, [v for pair in part for v in pair])
        while h.frames[-1:] != part[-1:]:
            await c.cycles(half * 40)
        await c.cycles(half * 100)
    assert [p for p, q in zip(h.frames, [None] + h.frames) if p != q] == [MIDDLE] + want
    # points which wait already leave with one frame each
    at = h.frames.index(want[1])
    assert h.frames[at:at + 7] == want[1:8]
    assert h.fastest == h.slowest == half * 2 * CLK_PS
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(khz=[1000, 1980, 2020])
async def xy2_100_receiver(dut, khz):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    s = Sender(b, khz)
    await c.run("xy2_100_head")
    await c.write(4, [0x2A5, 0x133])
    want = points(khz, 6)
    for x, y in [MIDDLE] * 3 + want:
        await s.frame(frame(x), frame(y))
    # wrong parity on x and another kind on y, then a frame of 17 bits, which costs one more frame
    await s.frame(frame(x ^ 0x0100) ^ 1, frame(0x1234, 7))
    good = len(s.answers)
    await s.frame(frame(0x7777), frame(0x7777), 17)
    await s.frame(frame(x), frame(y))
    xs = cocotb.start_soon(c.drain(1, len(want) + 1))
    for _ in range(12):
        await s.frame(frame(0x4321), frame(y))
    assert await xs == [p[0] for p in want] + [0x4321]
    assert await c.drain(2, len(want)) == [p[1] for p in want]
    assert await c.pull(1) == await c.pull(2) == [None]
    assert await c.read(0, 4) == [0x4321, y, 1, 1]
    status = 0x2A5 << 10 | 0x133
    assert s.answers[1:good] == [status] * (good - 1)
    assert s.answers[good + 2:] == [status] * 12
    assert (await c.status())["late"] == 0
