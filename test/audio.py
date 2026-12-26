# SPDX-License-Identifier: Apache-2.0
"""outside audio parts, wires are sck 0, ws 1, chip data out 2, chip data in 3"""

import cocotb
from cocotb.triggers import Timer

from board import now

SCK, WS, OUT, IN = 0, 1, 2, 3


class Codec:
    """clocked by the chip, gives frames of bits and keeps each half frame it hears"""

    def __init__(self, board, bits, words, late=30):
        self.b, self.bits = board, bits
        self.words = words          # 16 bit words to send, over and over
        self.late = late            # ns from falling sck to data
        self.halves = []            # ws level, then bits heard while it held
        self.rises = []             # times of rising sck
        self.falls = []

    async def run(self):
        b = self.b
        ws, half, pos = 1, [], None
        cocotb.start_soon(self.watch())
        while True:
            await b.change(SCK)
            if b.level[SCK]:
                self.rises.append(now())
                b.still(OUT, 10)
                b.still(WS, 10)
                half.append(b.level[OUT])
                if b.level[WS] != ws:
                    self.halves.append((ws, half))
                    ws, half = b.level[WS], []
                    if not ws and pos is None:
                        pos = 0
            else:
                self.falls.append(now())
                if pos is not None:
                    w = self.words[pos // 16 % len(self.words)]
                    cocotb.start_soon(self.give(w >> (15 - pos % 16) & 1))
                    pos += 1

    async def watch(self):
        """chip data holds for 10 ns after a rising sck"""
        b = self.b
        while True:
            await b.change(OUT)
            assert not b.level[SCK] or now() - b.since[SCK] >= 10_000 or not self.rises

    async def give(self, v):
        await Timer(self.late, "ns")
        self.b.drive(IN, v, "codec")

    def frames(self):
        """whole frames as left bits plus right bits"""
        h = self.halves[1:]
        return [l[1] + r[1] for l, r in zip(h[0::2], h[1::2])]


class Clocker:
    """clocks the chip, sends words over and over, and keeps frames it hears"""

    def __init__(self, board, bits, words, frame_ns):
        self.b, self.bits, self.words = board, bits, words
        self.half = round(frame_ns * 1000 / bits / 2)
        self.frames = []
        board.drive(SCK, 1, "clocker")
        board.drive(WS, 1, "clocker")
        board.drive(IN, 0, "clocker")

    async def run(self, frames):
        b, pos, heard = self.b, 0, []
        for _ in range(4):
            await self.bit(1, 0)
        for n in range(frames * self.bits):
            ws = n % self.bits >= self.bits // 2
            v = self.words[pos // 16 % len(self.words)] >> (15 - pos % 16) & 1
            # data lags ws by one sck
            heard.append(await self.bit(ws, v if n else 0))
            if n:
                pos += 1
        heard = heard[1:]
        self.frames = [heard[i:i + self.bits] for i in range(0, len(heard) - self.bits + 1, self.bits)]

    async def bit(self, ws, v):
        b = self.b
        b.drive(SCK, 0, "clocker")
        await Timer(5, "ns")
        b.drive(WS, int(ws), "clocker")
        b.drive(IN, v, "clocker")
        await Timer(self.half - 5000, "ps")
        b.still(OUT, 10)
        got = b.level[OUT]
        b.drive(SCK, 1, "clocker")
        await Timer(self.half, "ps")
        return got


def to_words(bits):
    return [int("".join(map(str, bits[i:i + 16])), 2) for i in range(0, len(bits), 16)]
