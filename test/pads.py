# SPDX-License-Identifier: Apache-2.0
"""outside shift registers, and game pads with their consoles"""

import cocotb
from cocotb.triggers import First, Timer

from board import now


class ShiftOut:
    """two 74hc595 in a chain, ser 1, srclk 3, rclk 0, limits at 4.5 V"""

    def __init__(self, board):
        self.b = board
        self.shift, self.out = 0, []
        self.fastest = 10**12

    async def run(self):
        b, rose, fell = self.b, -10**12, -10**12
        while True:
            await First(b.moved[3].wait(), b.moved[0].wait())
            t = now()
            if b.since[3] == t and b.level[3]:
                assert t - fell >= 20_000
                b.still(1, 25)
                self.fastest = min(self.fastest, t - rose)
                rose = t
                self.shift = (self.shift << 1 | b.level[1]) & 0xFFFF
            elif b.since[3] == t:
                assert t - rose >= 20_000
                fell = t
            elif b.level[0]:
                assert t - rose >= 19_000, "rclk too soon after srclk"
                self.out.append(self.shift)


class ShiftIn:
    """two 74hc165 in a chain, qh 2, clk 3, sh/ld 4, limits at 4.5 V"""

    def __init__(self, board):
        self.b = board
        self.inputs = 0
        self.shift = 0

    async def run(self):
        b, loaded = self.b, -10**12
        while True:
            await First(b.moved[3].wait(), b.moved[4].wait())
            t = now()
            if b.since[4] == t:
                assert not b.level[4] or t - loaded >= 20_000, "load pulse too short"
                self.shift = self.inputs
                loaded = t
            elif b.level[3] and b.level[4]:
                assert t - loaded >= 20_000, "clock too soon after load"
                self.shift = self.shift << 1 & 0xFFFF
            else:
                continue
            cocotb.start_soon(self.show(self.shift >> 15))

    async def show(self, v):
        await Timer(30, "ns")
        self.b.drive(2, v, "165")


class Pad:
    """nes or snes pad, latch 0, clock 1, data 2, a pressed button is low"""

    def __init__(self, board, bits):
        self.b, self.bits = board, bits
        self.pressed = 0
        self.widths = []            # latch pulses in ps

    async def run(self):
        b, shift, rose, fell = self.b, 0, 0, 0
        b.drive(2, 1, "pad")
        while True:
            await First(b.moved[0].wait(), b.moved[1].wait())
            if b.since[0] == now():
                if b.level[0]:
                    rose = now()
                else:
                    self.widths.append(now() - rose)
                shift = self.pressed << 1 | 1       # a pad gives low after its last button
                b.drive(2, 1 - (shift >> self.bits & 1), "pad")
                fell = now()
            elif b.level[1]:
                assert now() - fell >= 5_000_000, "clock too fast"
                shift = shift << 1 | 1
                await Timer(200, "ns")
                b.drive(2, 1 - (shift >> self.bits & 1), "pad")
            else:
                fell = now()


async def console(board, bits):
    """reads a pad the way a snes does, a 12 us latch, then 12 us a bit, sampled as clock falls"""
    b, v = board, 0
    b.drive(0, 1, "console")
    await Timer(12, "us")
    b.drive(0, 0, "console")
    await Timer(6, "us")
    for _ in range(bits):
        b.still(2, 1000)
        v = v << 1 | (1 - b.level[2])
        b.drive(1, 0, "console")
        await Timer(6, "us")
        b.drive(1, 1, "console")
        await Timer(6, "us")
    return v
