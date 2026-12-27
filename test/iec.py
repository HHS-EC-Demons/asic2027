# SPDX-License-Identifier: Apache-2.0
"""outside drive and controller for a commodore serial bus, times in us from its programmers guide"""

from collections import namedtuple

import cocotb

from pulse import Line, now, us

# attention response, listener ready, talker ready, bit set up, bit valid, frame taken, between bytes
Times = namedtuple("Times", "answer ready respond setup valid taken between")
FAST, SLOW = Times(5, 5, 1, 20, 20, 5, 100), Times(950, 300, 190, 120, 100, 950, 200)


class Bus:
    """three wires which anyone may pull low"""

    def __init__(self, c, who, times):
        self.c, self.who, self.t = c, who, times
        self.atn, self.clk, self.data = (Line(c, i) for i in range(3))

    async def until(self, ready, limit=None):
        end = None if limit is None else now() + limit
        while not ready():
            if end is not None and now() >= end:
                return False
            await us(1)
        return True

    async def hear(self, ended=lambda: False):
        """one byte and whether it is a last one, with data low before and after, or None once it ended"""
        await self.until(lambda: self.clk.level or ended())
        if ended():
            return None
        await us(self.t.ready)
        self.data.pull(self.who, False)
        last = not await self.until(lambda: not self.clk.level or ended(), 200)
        if last:
            await us(20)
            self.data.pull(self.who)
            await us(80)
            self.data.pull(self.who, False)
            assert await self.clk.wait(0, 61) is not None, "talker is slow after a last byte was noticed"
        v = 0
        for i in range(8):
            bit, moved = self.data.level, now()
            while not self.clk.level and not ended():
                if self.data.level != bit:
                    bit, moved = self.data.level, now()
                await us(1)
            if ended():
                return None
            up = now()
            assert up - moved >= 20, "bit came less than 20 us before its clock"
            await self.until(lambda: not self.clk.level or self.data.level != bit)
            assert now() - up >= 20, "bit was valid for less than 20 us"
            await self.until(lambda: not self.clk.level)
            v |= bit << i
        await us(self.t.taken)
        self.data.pull(self.who)
        return v, last

    async def say(self, v, last=False, bits=8):
        """one byte with clock low before and after"""
        await us(self.t.between)
        assert not self.data.level, "no listener"
        self.clk.pull(self.who, False)
        await self.data.wait(1)
        if last:
            start = now()
            low = await self.data.wait(0)
            assert 200 <= low - start
            assert await self.data.wait(1) - low >= 60
        await us(min(self.t.respond, 60 if last else 200))
        for i in range(bits):
            self.clk.pull(self.who)
            self.data.pull(self.who, not v >> i & 1)
            await us(self.t.setup)
            self.clk.pull(self.who, False)
            await us(self.t.valid)
        self.clk.pull(self.who)
        self.data.pull(self.who, False)
        if bits == 8:
            await us(1)
            assert await self.data.wait(0, 1000) is not None, "byte was not taken"


class Drive(Bus):
    """keeps what it hears and sends a file whenever it has to talk"""

    def __init__(self, c, times, addr, file):
        super().__init__(c, "drive", times)
        self.addr, self.file, self.heard = addr, file, []
        cocotb.start_soon(self.run())

    async def run(self):
        while True:
            await self.atn.wait(0)
            await us(self.t.answer)
            self.clk.pull(self.who, False)
            self.data.pull(self.who)
            role = 0
            while got := await self.hear(lambda: self.atn.level):
                b, _ = got
                if b in (0x3F, 0x5F):
                    role = 0
                elif b & 0x60 in (0x20, 0x40) and b & 0x9F == self.addr:
                    role = b & 0x60
                elif b < 0x60:
                    role = 0
                    self.data.pull(self.who, False)
                    await self.atn.wait(1)
                    break
                self.heard.append(b | 0x100)
            if role == 0x20:
                while got := await self.hear(lambda: not self.atn.level):
                    self.heard.append(got[0] | got[1] << 9)
            elif role == 0x40:
                await self.clk.wait(1)
                await us(10)
                self.clk.pull(self.who)
                self.data.pull(self.who, False)
                for i, b in enumerate(self.file):
                    await self.say(b, i == len(self.file) - 1)
                await us(60)
            self.clk.pull(self.who, False)
            self.data.pull(self.who, False)


class Controller(Bus):
    def __init__(self, c, times):
        super().__init__(c, "ctrl", times)

    async def attention(self, *data):
        """bytes for every device, which has to answer within 1 ms"""
        if self.atn.level:
            self.atn.pull(self.who)
            self.clk.pull(self.who)
            self.data.pull(self.who, False)
            await us(1)
            assert await self.data.wait(0, 1000) is not None, "no device"
        for b in data:
            await self.say(b)
        await us(20)

    async def data_phase(self, data):
        self.atn.pull(self.who, False)
        for i, b in enumerate(data):
            await self.say(b, i == len(data) - 1)

    async def release(self):
        self.atn.pull(self.who, False)
        self.clk.pull(self.who, False)
        await us(100)

    async def read(self):
        """turn around after a talk command, then bytes up to a last one"""
        self.data.pull(self.who)
        self.atn.pull(self.who, False)
        self.clk.pull(self.who, False)
        await us(1)
        assert await self.clk.wait(0, 1000) is not None, "no talker"
        out, last = [], False
        while not last:
            b, last = await self.hear()
            out.append(b)
        return out
