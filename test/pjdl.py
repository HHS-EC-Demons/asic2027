# SPDX-License-Identifier: Apache-2.0
"""outside pjon device on one wire, after pjdl 5.0, times in us"""

import cocotb
from cocotb.triggers import Timer

from board import Board, now
from chip import fresh

# data bit, pad bit, latency
MODES = {1: (44, 110, 13), 2: (40, 92, 10), 3: (28, 70, 8), 4: (26, 65, 5)}


def crc8(data):
    r = 0
    for b in data:
        r ^= b
        for _ in range(8):
            r = r >> 1 ^ (0x97 if r & 1 else 0)
    return r


def packet(to, by, data, ack=True):
    """a local pjon packet with a crc over its header and one over all"""
    head = [to, 2 | ack << 2, 6 + len(data)]
    body = head + [crc8(head), by] + list(data)
    return body + [crc8(body)]


async def setup(dut, mode, name, **defs):
    """our chip runs one program on uio0, a wire with a pull down"""
    c = await fresh(dut)
    b = Board(c)
    b.pull[0] = 0
    cocotb.start_soon(b.run())
    await c.frame(10, addr=2, words=[0x97, 0])
    bit, pad, latency = MODES[mode]
    await c.run(name, BIT=60 * bit, PAD=60 * pad, LATENCY=60 * latency, **defs)
    return c, b


class Device:
    def __init__(self, board, wire, mode=1, rate=1.0, stretch=0.0):
        self.b, self.wire = board, wire
        self.bit, self.pad, self.latency = MODES[mode]
        self.rate, self.stretch = rate, stretch     # clock error, then us more in each pad

    async def us(self, t):
        await Timer(max(1, round(t * self.rate * 1e6)), "ps")

    async def drive(self, v, t):
        self.b.drive(self.wire, v)
        await self.us(t)

    async def sync(self, n):
        for _ in range(n):
            await self.drive(1, self.pad + self.stretch)
            await self.drive(0, self.bit)

    async def byte(self, v):
        await self.sync(1)
        for i in range(8):
            await self.drive(v >> i & 1, self.bit)

    async def send(self, frame, wants=True):
        """returns an answer or None"""
        await self.sync(3)
        for v in frame:
            await self.byte(v)
        self.b.drive(self.wire, None)
        end = now() + (20 * len(frame) + self.latency) * 1e6
        while wants and now() < end:
            await self.us(6)
            if self.b.level[self.wire]:
                await self.b.fall(self.wire)
                return await self.take(None)
            await self.drive(1, self.bit / 4)
            self.b.drive(self.wire, None)
        return None

    async def take(self, start):
        """one byte, whose pad begins at start or at a next rise"""
        if start is None:
            await self.b.until(self.wire, 0)
            await self.b.rise(self.wire)
            start = now()
        await self.us(self.pad / 2)
        assert self.b.level[self.wire] and self.b.since[self.wire] <= start + 2e6, "no pad"
        await self.b.fall(self.wire)
        w = (now() - start) / 1e6
        assert -5 <= w - self.pad <= 17, f"pad of {w} us"
        v = 0
        await self.us(self.bit / 2)
        assert not self.b.level[self.wire]
        for i in range(8):
            await self.us(self.bit)
            v |= self.b.level[self.wire] << i
        await self.us(self.bit / 2)
        return v

    async def hear(self, answer=None):
        """a frame, whose third byte is its length, then answer once its sender ends a short pulse"""
        for i in range(3):
            await self.b.rise(self.wire)
            start = now()
            await self.b.fall(self.wire)
            w = (now() - start) / 1e6
            assert -5 <= w - self.pad <= 17, f"pad of {w} us"
            await self.us(self.bit * 3 / 4)
            assert not self.b.level[self.wire]
        out = [await self.take(None)]
        while len(out) < 3 or len(out) < out[2]:
            out.append(await self.take(now()))
        if answer is not None:
            await self.b.until(self.wire, 0)
            await self.b.rise(self.wire)
            start = now()
            await self.b.fall(self.wire)
            w = (now() - start) / 1e6
            assert -5 <= w - self.bit / 4 <= 10, f"short pulse of {w} us"
            await self.us(self.latency / 2)
            await self.sync(1)
            await self.byte(answer)
            self.b.drive(self.wire, None)
        return out
