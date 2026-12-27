# SPDX-License-Identifier: Apache-2.0
"""primary ac'97 codec, which makes bit_clk, times in ps"""

import random

import cocotb
from cocotb.triggers import Timer

from board import UI, UO, now

BIT_CLK, SDATA_IN, SDATA_OUT, SYNC, RESET = UI, UI + 1, UO, UO + 1, UO + 2
PERIOD, JITTER, SETUP, HOLD = 81380, 750, 10000, 10000


class Codec:
    """high is how long bit_clk stays high, delay how long data moves after its rise, all in ns"""

    def __init__(self, board, high, delay, asleep=3):
        self.b, self.high, self.delay, self.asleep = board, high * 1000, delay * 1000, asleep
        self.regs = {0x02: 0x8000, 0x7C: 0x4352, 0x7E: 0x5914}
        self.answer = None
        self.played = []        # frame number and samples of slots 3 and 4
        self.record = []        # pairs of samples to send
        self.frames = 0
        self.r = random.Random(97)
        board.drive(BIT_CLK, 0)
        board.drive(SDATA_IN, 0)
        cocotb.start_soon(self.run())

    async def run(self):
        b = self.b
        await b.until(RESET, 0)
        t = now()
        await b.until(RESET, 1)
        assert now() - t >= 1000000, "reset was shorter than 1 us"
        assert not b.level[SYNC] and not b.level[SDATA_OUT], "a codec would start a test mode"
        await Timer(200, "ns")
        at, was, got, send = None, 0, 0, 0
        while True:
            b.drive(BIT_CLK, 1)
            await Timer(self.delay, "ps")
            b.drive(SDATA_IN, 0 if at is None else send >> (255 - at) & 1)
            await Timer(self.high - self.delay, "ps")
            b.drive(BIT_CLK, 0)
            sync, bit = b.level[SYNC], b.level[SDATA_OUT]
            b.still(SYNC, SETUP / 1000)
            b.still(SDATA_OUT, SETUP / 1000)
            await Timer(HOLD, "ps")
            assert (b.level[SYNC], b.level[SDATA_OUT]) == (sync, bit), "moved within hold time"
            if at is None:
                at = 0 if sync and not was else None
            else:
                got = got << 1 | bit
                assert sync == ((at + 1) % 256 < 16), f"sync is {sync} at bit {at}"
                at = (at + 1) % 256
            if at == 0:
                if got:
                    self.take([got >> 240] + [got >> 20 * (12 - n) & 0xFFFFF for n in range(1, 13)])
                self.frames += 1
                got, send = 0, self.give()
            was = sync
            await Timer(PERIOD - self.high - HOLD + self.r.randrange(-JITTER, JITTER), "ps")

    def take(self, slots):
        tag = slots[0]
        assert tag >> 15 and not tag & 7
        assert all(tag >> 15 - n & 1 or not v for n, v in enumerate(slots)), "a slot is not valid and not 0"
        if tag & 0x4000:
            reg = slots[1] >> 12 & 0x7F
            assert not slots[1] & 0xFFF and not slots[2] & 15
            if slots[1] >> 19:
                assert not tag & 0x2000
                self.answer = reg, self.regs.get(reg, 0)
            else:
                assert tag & 0x2000
                self.regs[reg] = slots[2] >> 4
        if tag & 0x1800:
            assert tag & 0x1800 == 0x1800 and not (slots[3] | slots[4]) & 15
            self.played.append((self.frames, slots[3] >> 4, slots[4] >> 4))

    def give(self):
        """a frame for our chip, slots which are not valid hold noise"""
        slots, tag = [self.r.randrange(1 << 20) for _ in range(12)], 0
        if self.frames > self.asleep:
            tag = 0x8000
            if self.answer:
                tag |= 0x6000
                slots[:2] = self.answer[0] << 12, self.answer[1] << 4
                self.answer = None
            if self.record:
                tag |= 0x1800
                slots[2:4] = (v << 4 | 15 for v in self.record.pop(0))
        v = tag
        for s in slots:
            v = v << 20 | s
        return v
