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


ATT, CMD, DAT, CLK, ACK = 0, 1, 2, 3, 4


class Over(Exception):
    """att rose"""


class PsxPad:
    """digital pad, moves dat as clk falls, reads cmd as clk rises, acks all but its last byte"""

    def __init__(self, board, ack_us=8):
        self.b, self.ack_us = board, ack_us
        self.buttons = 0xFFFF       # 0 is pressed
        self.heard = []
        self.fastest = 10**12

    async def edge(self, v):
        b = self.b
        while True:
            await First(b.moved[CLK].wait(), b.moved[ATT].wait())
            if b.level[ATT]:
                raise Over
            if b.level[CLK] == v:
                return

    async def trade(self, out):
        b, v = self.b, 0
        for i in range(8):
            await self.edge(0)
            t = now()
            await Timer(500, "ns")
            b.drive(DAT, None if out >> i & 1 else 0, "pad")
            await self.edge(1)
            assert now() - t >= 1_900_000, "clk low under 1.9 us"
            self.fastest = min(self.fastest, 2 * (now() - t))
            b.still(CMD, 1000)
            v |= b.level[CMD] << i
        self.heard.append(v)
        return v

    async def ack(self):
        await Timer(self.ack_us, "us")
        self.b.drive(ACK, 0, "pad")
        await Timer(2500, "ns")
        self.b.drive(ACK, None, "pad")

    async def run(self):
        b = self.b
        while True:
            await b.fall(ATT)
            try:
                if await self.trade(0xFF) == 0x01:
                    await self.ack()
                    if await self.trade(0x41) == 0x42:
                        for v in (0x5A, self.buttons & 255, self.buttons >> 8):
                            await self.ack()
                            await self.trade(v)
            except Over:
                pass
            await b.until(ATT, 1)
            b.drive(DAT, None, "pad")


class PsxConsole:
    def __init__(self, board, khz=250):
        self.b = board
        self.half = round(500_000 / khz)
        self.waits = []             # from last clock to each ack in ns
        for w in (ATT, CMD, CLK):
            board.drive(w, 1, "console")

    async def frame(self, data):
        """gives bytes read until one gets no ack in 100 us"""
        b, out = self.b, []
        b.drive(ATT, 0, "console")
        await Timer(20, "us")
        for n, v in enumerate(data):
            got = 0
            for i in range(8):
                b.drive(CLK, 0, "console")
                b.drive(CMD, v >> i & 1, "console")
                await Timer(self.half, "ns")
                b.still(DAT, 500)
                got |= b.level[DAT] << i
                b.drive(CLK, 1, "console")
                await Timer(self.half, "ns")
            out.append(got)
            start = now()
            ack = cocotb.start_soon(b.fall(ACK))
            await First(ack, Timer(100, "us"))
            if not ack.done():
                ack.cancel()
                break
            self.waits.append((now() - start) // 1000)
            await b.rise(ACK)
            await Timer(2, "us")
        b.drive(ATT, 1, "console")
        b.drive(CMD, 1, "console")
        await Timer(20, "us")
        return out
