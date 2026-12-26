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
