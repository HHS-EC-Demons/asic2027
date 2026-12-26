# SPDX-License-Identifier: Apache-2.0
"""outside i2c parts on open drain wires, scl 2, sda 3, with limits from the i2c bus specification"""

import cocotb
from cocotb.triggers import First, Timer

from board import Board, now
from chip import fresh

SCL, SDA = 2, 3

# ns, low, high, start hold, start setup, stop setup, free time, data setup, longest wait for data
LIMITS = {
    100: (4700, 4000, 4000, 4700, 4000, 4700, 250, 3450),
    400: (1300, 600, 600, 600, 600, 1300, 100, 900),
    1000: (500, 260, 260, 260, 260, 500, 50, 450),
}


def crc8(data):
    """smbus packet error check, x8 + x2 + x + 1"""
    c = 0
    for v in data:
        c ^= v
        for _ in range(8):
            c = (c << 1 ^ 0x07 if c & 0x80 else c << 1) & 0xFF
    return c


class Start(Exception):
    pass


class Stop(Exception):
    pass


class Lost(Exception):
    pass


class Watcher:
    """checks every edge against a speed class and keeps each transfer as (byte, ack) pairs"""

    def __init__(self, board, khz, target=False):
        self.b, self.khz = board, khz
        self.target = target        # only a part that leaves scl alone has a limit on late data
        self.log = []
        self.fastest = 10**12

    async def run(self):
        b = self.b
        low, high, hold, setup, stop, free, data, valid = [v * 1000 for v in LIMITS[self.khz]]
        up = down = begun = ended = -10**12
        moved = -10**12
        bits, busy = [], False
        while True:
            await First(b.moved[SCL].wait(), b.moved[SDA].wait())
            t, c, d = now(), b.level[SCL], b.level[SDA]
            assert (b.since[SCL] == t) != (b.since[SDA] == t), "scl and sda moved together"
            if b.since[SDA] == t:
                moved = t
                if not c:
                    assert t - down <= valid or not self.target, "data came too late after scl fell"
                    continue
                if d:
                    assert t - up >= stop, "stop setup"
                    ended, busy = t, False
                else:
                    if busy:
                        assert t - up >= setup, "start setup"
                    else:
                        assert t - ended >= free, "bus free time"
                    begun, busy, bits = t, True, []
                    self.log.append([])
            elif c:
                assert t - down >= low, f"scl low for {t - down} ps"
                assert t - moved >= data, "data setup"
                if up > begun:
                    self.fastest = min(self.fastest, t - up)
                up = t
                bits.append(d)
                if len(bits) == 9:
                    v = int("".join(map(str, bits[:8])), 2)
                    self.log[-1].append((v, 1 - bits[8]))
                    bits = []
            else:
                down = t
                assert t - max(up, begun) >= (hold if begun > up else high), "scl high too short"

    def clean(self):
        assert self.fastest >= 1e9 / self.khz * 0.999, "scl is too fast"
        assert not self.b.clashes, "something drove a wire high"


class Side:
    def __init__(self, board, name):
        self.b, self.name = board, name

    def pull(self, wire, v):
        self.b.drive(wire, None if v else 0, self.name)


class Memory(Side):
    """registers at a 7 or 10 bit address, a first byte picks one, and pec adds check bytes"""

    def __init__(self, board, addr, ten=False, pec=False, stretch=0, reads=2, delay=100):
        super().__init__(board, f"mem{addr}")
        self.addr, self.ten, self.pec, self.reads = addr, ten, pec, reads
        self.stretch, self.delay = stretch, delay
        self.mem = [(i * 13 + 5) & 255 for i in range(256)]
        self.ptr = 0
        self.spoil = 0              # flips bits of a check byte sent
        self.bad = 0                # wrong check bytes heard
        self.crc = []

    async def bit(self):
        """a bit at a rising scl, then waits for scl to fall"""
        b = self.b
        await b.to(SCL, 1)
        v = b.level[SDA]
        while True:
            await First(b.moved[SCL].wait(), b.moved[SDA].wait())
            if not b.level[SCL]:
                return v
            raise Stop if b.level[SDA] else Start

    async def byte(self):
        v = 0
        for _ in range(8):
            v = v << 1 | await self.bit()
        self.crc.append(v)
        return v

    async def ack(self):
        await Timer(self.delay, "ns")
        self.pull(SDA, 0)
        if self.stretch:
            self.pull(SCL, 0)
            await Timer(self.stretch, "ns")
            self.pull(SCL, 1)
        await self.bit()
        await Timer(self.delay, "ns")
        self.pull(SDA, 1)

    async def send(self, v):
        for i in reversed(range(8)):
            self.pull(SDA, v >> i & 1)
            await self.bit()
            await Timer(self.delay, "ns")
        self.pull(SDA, 1)
        return not await self.bit()

    async def run(self):
        b = self.b
        event = None
        while True:
            try:
                if event is not Start:
                    await b.fall(SDA)
                    if not b.level[SCL]:
                        continue
                    self.crc = []
                    self.chosen = False     # a 10 bit read needs this address written first
                event = None
                await b.until(SCL, 0)
                await self.transfer()
            except (Start, Stop) as e:
                event = type(e)

    async def transfer(self):
        head = await self.byte()
        if self.ten:
            if head >> 1 != 0x78 | self.addr >> 8:
                return
            if head & 1 and not self.chosen:
                return
        elif head >> 1 != self.addr:
            return
        await self.ack()
        if self.ten and not head & 1:
            if await self.byte() != self.addr & 255:
                return
            self.chosen = True
            await self.ack()
        if head & 1:
            n, going = 0, True
            while going:
                await Timer(self.delay, "ns")
                if self.pec and n == self.reads:
                    v = crc8(self.crc) ^ self.spoil
                else:
                    v = self.mem[self.ptr]
                    self.ptr = (self.ptr + 1) & 255
                self.crc.append(v)
                going = await self.send(v)
                n += 1
        else:
            await self.hear()

    async def hear(self):
        got = []
        try:
            self.ptr = await self.byte()
            await self.ack()
            while True:
                got.append(await self.byte())
                await self.ack()
        except Stop:
            if self.pec and got:
                if crc8(self.crc):
                    self.bad += 1
                    raise
                got.pop()
            for v in got:
                self.mem[self.ptr] = v
                self.ptr = (self.ptr + 1) & 255
            raise


class Controller(Side):
    """backs off when it lets sda go and finds it low, and follows a shared clock"""

    def __init__(self, board, khz, name="ctrl"):
        super().__init__(board, name)
        low, high, self.hold, self.setup, self.stopping, self.free, *_ = LIMITS[khz]
        period = 1e6 / khz
        self.high = max(high, round(period * 0.4))
        self.low = max(low, round(period - self.high))

    async def start(self, join=False):
        """join starts just after someone else did"""
        b = self.b
        if join:
            await b.fall(SDA)
            await Timer(60, "ns")
        else:
            while not (b.level[SCL] and b.level[SDA]
                       and now() - max(b.since[SCL], b.since[SDA]) >= self.free * 1000):
                await Timer(50, "ns")
        self.pull(SDA, 0)
        await Timer(self.hold, "ns")
        self.pull(SCL, 0)

    async def again(self):
        await Timer(self.low // 3, "ns")
        self.pull(SDA, 1)
        await Timer(self.low, "ns")
        self.pull(SCL, 1)
        await self.b.until(SCL, 1)
        await Timer(self.setup, "ns")
        self.pull(SDA, 0)
        await Timer(self.hold, "ns")
        self.pull(SCL, 0)

    async def stop(self):
        await Timer(self.low // 3, "ns")
        self.pull(SDA, 0)
        await Timer(self.low, "ns")
        self.pull(SCL, 1)
        await self.b.until(SCL, 1)
        await Timer(self.stopping, "ns")
        self.pull(SDA, 1)
        await Timer(self.free, "ns")

    async def bit(self, v, mine=True):
        b = self.b
        await Timer(self.low // 3, "ns")
        self.pull(SDA, v)
        await Timer(self.low - self.low // 3, "ns")
        self.pull(SCL, 1)
        await b.until(SCL, 1)
        got = b.level[SDA]
        if mine and v and not got:
            raise Lost
        await First(Timer(self.high, "ns"), b.moved[SCL].wait())
        self.pull(SCL, 0)
        return got

    async def write(self, v):
        for i in reversed(range(8)):
            await self.bit(v >> i & 1)
        return not await self.bit(1, mine=False)

    async def read(self, ack):
        v = 0
        for _ in range(8):
            v = v << 1 | await self.bit(1, mine=False)
        await self.bit(0 if ack else 1)
        return v

    async def send(self, addr, data, stop=True):
        """a whole write, gives how many bytes were answered"""
        await self.start()
        n = 0
        for v in [addr << 1] + data:
            if not await self.write(v):
                break
            n += 1
        if stop:
            await self.stop()
        return n

    async def fetch(self, addr, n, again=False):
        await (self.again() if again else self.start())
        if not await self.write(addr << 1 | 1):
            await self.stop()
            return None
        out = [await self.read(i < n - 1) for i in range(n)]
        await self.stop()
        return out

    async def compete(self, data):
        """a write that begins with someone else, gives count of bytes sent before a loss, or None"""
        await self.start(join=True)
        for i, v in enumerate(data):
            try:
                assert await self.write(v), "no answer"
            except Lost:
                return i
        await self.stop()
        return None


async def setup(dut, khz, target=False):
    c = await fresh(dut)
    b = Board(c)
    w = Watcher(b, khz, target)
    cocotb.start_soon(b.run())
    cocotb.start_soon(w.run())
    await c.frame(0xA, addr=2, words=[0x00E0, 0])
    return c, b, w
