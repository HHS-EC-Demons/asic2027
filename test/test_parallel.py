# SPDX-License-Identifier: Apache-2.0
"""outside display and controller of an 8080 bus, a cycle takes 66 ns, clk 15 ns each way, data 10 ns around a rise"""

import os
import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, Board, now
from chip import CLK_PS, fresh

EDGES = [0] * 4 + [0xFF] * 4 + [1 << i for i in range(8)]


def wires(data):
    """8 words for 16 bytes, one for each wire"""
    return [sum((b >> n & 1) << 15 - k for k, b in enumerate(data[i:i + 16]))
            for i in range(0, len(data), 16) for n in range(8)]


def plain(words):
    return [sum((w >> 15 - k & 1) << n for n, w in enumerate(words[i:i + 8]))
            for i in range(0, len(words), 8) for k in range(16)]


def sample(seed, n):
    r = random.Random(seed)
    return [r.getrandbits(8) for _ in range(n)]


class Display:
    def __init__(self, board, clk=UO, select=UO + 1):
        self.b, self.clk, self.select = board, clk, select
        self.bytes, self.times = [], []

    async def run(self):
        b = self.b
        rose = 0
        while True:
            await b.fall(self.clk)
            assert not b.level[self.select] and now() - b.since[self.select] >= 15_000
            assert now() - rose >= 15_000
            fell = now()
            await b.rise(self.clk)
            assert now() - fell >= 15_000 and now() - rose >= 66_000, "clk is too fast"
            rose = now()
            for w in range(8):
                b.still(w, 10)
            self.bytes.append(sum(b.level[w] << w for w in range(8)))
            self.times.append(rose)
            await Timer(10, "ns")
            assert all(b.since[w] <= rose for w in range(8)), "data moved too soon"


HOLD = 1000 + int(os.environ.get("EDGES") or 0)    # ps, clk itself may come late at our chip


class Controller:
    """data is right only from 20 ns before a rising clk to 1 ns after"""

    def __init__(self, board, period, clk=UI, select=UI + 1):
        self.b, self.period, self.clk, self.select = board, period, clk, select
        for w in (clk, select):
            board.drive(w, 1)

    def put(self, v):
        for w in range(8):
            self.b.drive(w, v >> w & 1)

    async def send(self, data):
        b, half = self.b, self.period // 2
        b.drive(self.select, 0)
        await Timer(15, "ns")
        for v in data:
            b.drive(self.clk, 0)
            self.put(v ^ 0xFF)
            await Timer(half - 20_000, "ps")
            self.put(v)
            await Timer(20, "ns")
            b.drive(self.clk, 1)
            await Timer(HOLD, "ps")
            self.put(v ^ 0xFF)
            await Timer(half - HOLD, "ps")
        b.drive(self.select, 1)
        await Timer(1, "us")


@cocotb.test()
@cocotb.parametrize(half=[2, 4])
async def parallel_sender(dut, half):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("parallel_tx", HALF=half)
    d = Display(b)
    cocotb.start_soon(d.run())
    sent = []
    for data in (EDGES, sample(half, 256), sample(1, 32)):
        await c.write(0, wires(data))
        await c.push(0, [len(data) // 16])
        assert await c.drain(1, 1) == [1]
        sent += data
        assert d.bytes == sent
        assert b.level[UO + 1] == 1
    gaps = {q - p for p, q in zip(d.times[16:272], d.times[17:272])}
    assert gaps == {2 * half * CLK_PS}, "256 bytes should leave without a gap"
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(period=[66_700, 100_000, 1_000_000])
async def parallel_receiver(dut, period):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    h = Controller(b, period)
    await c.run("parallel_rx")
    data = sample(period, 256)
    await h.send(EDGES)
    # 5 bytes, then select rises and drops them
    await h.send(data[:5])
    await h.send(data[:16])
    assert await c.drain(0, 2) == [0, 8]
    assert plain(await c.read(0, 16)) == EDGES + data[:16]
    await h.send(data + data[:7])
    assert await c.drain(0, 16) == [(16 + 8 * i) & 127 for i in range(16)]
    got = plain(await c.read(0, 128))
    assert got[32:] + got[:32] == data
    assert await c.pull(0) == [None]
    assert (await c.status())["late"] == 0
