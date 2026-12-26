# SPDX-License-Identifier: Apache-2.0
"""outside display parts, a tm1637 on two wires and an hd44780 on seven"""

import cocotb
from cocotb.triggers import First, Timer

from board import now


class Tm1637:
    """clk 0, dio 1, open drain, low bit first, holds dio low for a ninth clock as its answer"""

    def __init__(self, board, clk=0, dio=1):
        self.b, self.clk, self.dio = board, clk, dio
        self.ram = [0] * 6
        self.at = 0
        self.step = True
        self.light = None           # brightness 0 to 7 once switched on
        self.keys = 0xFF
        self.fastest = 10**12
        self.deaf = False
        self.errors = []

    def pull(self, v):
        self.b.drive(self.dio, None if v else 0, "tm")

    async def run(self):
        """one step per change of a wire"""
        b = self.b
        up = down = moved = -10**12
        bits, first, reading, state = [], True, False, "idle"
        while True:
            await First(b.moved[self.clk].wait(), b.moved[self.dio].wait())
            t, c, d = now(), b.level[self.clk], b.level[self.dio]
            if b.since[self.dio] == t:
                moved = t
                if c:                   # a start or a stop
                    state, first, reading, bits = ("idle" if d else "bits"), True, False, []
                    if not d:
                        up = t
                continue
            if c:
                if t - down < 400_000:
                    self.errors.append("clk low too short")
                if t - moved < 100_000:
                    self.errors.append("dio setup")
                self.fastest = min(self.fastest, t - up)
                up = t
                if state == "bits":
                    bits.append(d)
                continue
            if t - up < 400_000:
                self.errors.append("clk high too short")
            down = t
            if state == "ack":
                self.pull(1)
                state, bits = "bits", []
                if reading:
                    self.pull(self.keys & 1)
            elif state == "bits" and len(bits) == 8:
                v = sum(x << i for i, x in enumerate(bits))
                if reading:
                    reading = False
                    self.pull(1)
                    state = "idle"
                    continue
                state = "ack"
                if not self.deaf:
                    self.pull(0)
                reading = self.byte(v, first)
                first = False
            elif state == "bits" and reading:
                self.pull(self.keys >> len(bits) & 1)

    def byte(self, v, first):
        """true if a byte of keys follows"""
        if not first:
            self.ram[self.at] = v
            if self.step:
                self.at = (self.at + 1) % 6
        elif v >> 6 == 1:
            self.step = not v & 4
            return v & 3 == 2
        elif v >> 6 == 3:
            self.at = v & 7
        elif v >> 6 == 2:
            self.light = v & 7 if v & 8 else None
        return False


class Lcd:
    """hd44780 with e 0, rs 1, rw 2 and d4 to d7 on 4 to 7, limits for a 2.7 V supply"""

    E, RS, RW, D = 0, 1, 2, (4, 5, 6, 7)

    def __init__(self, board, power_ms):
        self.b, self.power = board, power_ms * 10**9
        self.ram = [0x20] * 128
        self.ac = 0
        self.until = 0              # busy until this time
        self.wake = []              # times of first four half bytes
        self.half = None
        self.modes = set()

    def nibble(self):
        return sum(self.b.level[w] << i for i, w in enumerate(self.D))

    async def run(self):
        b, rose = self.b, -10**12
        while True:
            await b.rise(self.E)
            t = now()
            assert t - rose >= 1_000_000, "e cycle under 1 us"
            rose = t
            for w in (self.RS, self.RW):
                b.still(w, 60)
            read, rs = b.level[self.RW], b.level[self.RS]
            if read:
                assert not int(b.chip.dut.uio_oe.value) & 0xF0, "chip drives data in a read"
                busy = now() < self.until
                v = self.ram[self.ac] if rs else busy << 7 | self.ac
                v = v >> 4 if self.half is None else v & 15
                cocotb.start_soon(self.show(v))
            await b.fall(self.E)
            assert now() - rose >= 450_000, "e pulse under 450 ns"
            if read:
                for w in self.D:
                    b.drive(w, None, "lcd")
                self.step(None, rs)
            else:
                for w in self.D:
                    b.still(w, 195)
                v, t = self.nibble(), now()
                await Timer(20, "ns")
                assert all(b.since[w] <= t for w in self.D + (self.RS, self.RW)), "hold after e"
                self.step(v, rs)

    async def show(self, v):
        await Timer(360, "ns")
        for i, w in enumerate(self.D):
            self.b.drive(w, v >> i & 1, "lcd")

    def step(self, v, rs):
        """takes a half byte written, or None for one read"""
        if len(self.wake) < 4:
            assert v == (3 if len(self.wake) < 3 else 2) and not rs, "wrong wake up"
            self.wake.append(now())
            if len(self.wake) == 4:
                a = self.wake
                assert a[0] >= self.power and a[1] - a[0] >= 4_100_000_000
                assert a[2] - a[1] >= 100_000_000 and a[3] - a[2] >= 37_000_000
                self.until = now() + 37_000_000
            return
        if self.half is None:
            self.half = v if v is not None else -1
            return
        half, self.half = self.half, None
        if v is None:
            if rs:
                self.next()
            return
        assert now() >= self.until, "write while busy"
        v |= half << 4
        self.until = now() + 37_000_000
        if rs:
            self.ram[self.ac] = v
            self.next()
        elif v & 0x80:
            self.ac = v & 127
        elif v == 0x01:
            self.ram, self.ac = [0x20] * 128, 0
            self.until = now() + 1_520_000_000
        else:
            self.modes.add(v)

    def next(self):
        self.ac = {0x27: 0x40, 0x67: 0}.get(self.ac, self.ac + 1)
