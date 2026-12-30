# SPDX-License-Identifier: Apache-2.0
"""outside ps/2 devices, from ibm ps/2 keyboard and auxiliary device interface timings"""

from cocotb.triggers import First, Timer

from board import now

CLK, DATA = 2, 3
US = 1_000_000


def odd(v):
    return bin(v).count("1") % 2 ^ 1


class Lines:
    def __init__(self, board, who):
        self.b, self.who = board, who

    def clk(self, v):
        self.b.drive(CLK, 0 if v == 0 else None, self.who)

    def data(self, v):
        self.b.drive(DATA, 0 if v == 0 else None, self.who)

    async def quiet(self, us):
        """clock stays high this long"""
        b = self.b
        while b.level[CLK] == 0 or now() - b.since[CLK] < us * US:
            await Timer(1, "us")


class Device(Lines):
    """keyboard, makes every clock pulse"""

    def __init__(self, board, half_us):
        super().__init__(board, "device")
        self.half = half_us
        self.got = []
        self.stopped = 0
        self.answer = True

    async def send(self, byte, spoil=0, bits=11):
        """true once all bits are out, false if a host held clock low"""
        await self.quiet(50)
        b = self.b
        v = byte << 1 | (odd(byte) ^ spoil) << 9 | 1 << 10
        for i in range(bits):
            await Timer(self.half - 10, "us")
            if not b.level[CLK]:
                self.data(1)
                self.stopped += 1
                return False
            self.data(v >> i & 1)
            await Timer(10, "us")
            self.clk(0)
            await Timer(self.half, "us")
            self.clk(1)
        self.data(1)
        return True

    async def listen(self):
        """answers a host that asks to send"""
        b = self.b
        while True:
            await Timer(2, "us")
            if b.level[CLK] or b.held[CLK].get("device") == 0:
                continue
            await Timer(1, "us")
            if b.level[CLK]:            # that was our own pulse ending
                continue
            low = b.since[CLK]
            await b.rise(CLK)
            assert now() - low >= 100 * US, "clock was not held low for 100 us"
            assert b.level[DATA] == 0, "no request to send"
            if not self.answer:
                continue
            v = 0
            for i in range(10):
                await Timer(self.half, "us")
                self.clk(0)
                await Timer(self.half, "us")
                self.clk(1)
                await Timer(5, "us")
                b.still(DATA, 5000)
                v |= b.level[DATA] << i
            assert v >> 9 == 1, "no stop bit"
            assert v >> 8 & 1 == odd(v & 255), "bad parity"
            await Timer(self.half - 10, "us")
            self.data(0)
            await Timer(10, "us")
            self.clk(0)
            await Timer(self.half, "us")
            self.clk(1)
            self.data(1)
            self.got.append(v & 255)


class Host(Lines):
    def __init__(self, board):
        super().__init__(board, "host")

    async def receive(self):
        """one frame, with every time in it checked"""
        b, v = self.b, 0
        for i in range(11):
            await b.fall(CLK)
            t = now()
            if i:
                assert 30 * US <= t - rise <= 50 * US, f"clock high for {(t - rise) / US} us"
            setup = t - b.since[DATA]
            if setup < 50 * US:
                assert 5 * US <= setup <= 25 * US, f"data moved {setup / US} us before clock"
            v |= b.level[DATA] << i
            await b.rise(CLK)
            rise = now()
            assert 30 * US <= rise - t <= 50 * US, f"clock low for {(rise - t) / US} us"
        assert v & 1 == 0 and v >> 10 == 1, "bad start or stop"
        byte = v >> 1 & 255
        assert v >> 9 & 1 == odd(byte), "bad parity"
        return byte

    async def stop(self, us=100):
        """hold a device off"""
        self.clk(0)
        await Timer(us, "us")
        self.clk(1)

    async def send(self, byte, spoil=0, late=0):
        """true if a device takes it, data moves while clock is low, or this many us after it has risen"""
        b = self.b
        v = byte | (odd(byte) ^ spoil) << 8 | 1 << 9
        self.clk(0)
        await Timer(110, "us")
        self.data(0)
        await Timer(5, "us")
        self.clk(1)
        for i in range(10):
            await First(b.moved[CLK].wait(), Timer(15, "ms"))
            if b.level[CLK]:
                await b.fall(CLK)
            if late:
                await b.rise(CLK)
            await Timer(round((late or 1) * 1000), "ns")
            self.data(v >> i & 1)
            if not late:
                await b.rise(CLK)
        await b.fall(CLK)
        took = b.level[DATA] == 0
        await b.rise(CLK)
        return took
