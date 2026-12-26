# SPDX-License-Identifier: Apache-2.0
"""outside can nodes and bus, written from iso 11898-1, all timing in ps"""

import cocotb
from cocotb.triggers import Event, First, Timer


def crc15(bits):
    c = 0
    for b in bits:
        top = c >> 14 & 1 ^ b
        c = c << 1 & 0x7FFF
        if top:
            c ^= 0x4599
    return [c >> i & 1 for i in range(14, -1, -1)]


def field(v, n):
    return [v >> i & 1 for i in range(n - 1, -1, -1)]


def value(bits):
    v = 0
    for b in bits:
        v = v << 1 | b
    return v


class Frame:
    def __init__(self, ident, data=(), ext=False, remote=False, length=None):
        self.ident, self.data, self.ext, self.remote = ident, list(data), ext, remote
        self.length = len(self.data) if length is None else length

    def bits(self):
        """start of frame to crc, before stuffing"""
        out = [0]
        if self.ext:
            out += field(self.ident >> 18, 11) + [1, 1] + field(self.ident & 0x3FFFF, 18)
            out += [int(self.remote), 0, 0]
        else:
            out += field(self.ident, 11) + [int(self.remote), 0, 0]
        out += field(self.length, 4)
        if not self.remote:
            for b in self.data:
                out += field(b, 8)
        return out + crc15(out)

    def key(self):
        return self.ident, self.ext, self.remote, self.length, tuple(self.data)

    def __eq__(self, other):
        return self.key() == other.key()

    def __repr__(self):
        return f"{self.ident:x} ext {self.ext} rtr {self.remote} len {self.length} {bytes(self.data).hex()}"


def stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            last = 1 - b
            out.append(last)
            run = 1
    return out


class Bus:
    """wired and of all senders, each node is delay away from it"""

    def __init__(self, delay_ns=60):
        self.delay = delay_ns
        self.nodes = []
        self.level = 1

    def attach(self, hear):
        """returns a function a node drives its tx with"""
        node = {"out": 1, "hear": hear}
        self.nodes.append(node)

        async def later(v):
            await Timer(self.delay, "ns")
            node["out"] = v
            level = min(n["out"] for n in self.nodes)
            if level != self.level:
                self.level = level
                await Timer(self.delay, "ns")
                for n in self.nodes:
                    n["hear"](level)

        return lambda v: cocotb.start_soon(later(v))


async def attach_chip(bus, chip, rx=0, tx=0):
    drive = bus.attach(lambda v: chip.set_ui(rx, v))
    last = 1
    while True:
        await chip.dut.uo_out.value_change
        v = chip.uo(tx)
        if v != last:
            last = v
            drive(v)


class CanError(Exception):
    pass


class Node:
    """one controller with 16 quanta per bit, sample after 12, jump width 3"""

    QUANTA, SAMPLE, JUMP = 16, 12, 3

    def __init__(self, bus, rate, error=0.0, name="node"):
        self.name = name
        self.tq = round(1e12 / rate / self.QUANTA * (1 + error))
        self.rx = 1
        self.edge = Event()
        self.drive = bus.attach(self.hear)
        self.queue, self.sent, self.got, self.errors = [], [], [], []
        self.lost = 0
        self.wake = Event()
        self.last = 1           # level at last sample point

    def hear(self, v):
        self.rx = v
        self.edge.set()

    def send(self, frame):
        self.queue.append(frame)
        self.wake.set()

    async def bit(self, v, n=0):
        """send one bit from quantum n on, return level at its sample point"""
        self.drive(v)
        end, sample = self.QUANTA, self.SAMPLE
        got, seen, moved = None, self.rx, False
        while n < end:
            await Timer(self.tq, "ps")
            n += 1
            if n == sample:
                got = self.last = self.rx
            if self.rx == 0 and seen == 1 and self.last == 1 and not moved:
                moved = True
                if got is None:
                    if v == 1:  # late edge makes this bit longer, unless it is our own
                        late = min(n - 1, self.JUMP)
                        sample, end = sample + late, end + late
                else:           # early edge ends this bit sooner
                    end = max(n, end - self.JUMP)
            seen = self.rx
        return got

    async def run(self):
        quiet = 0
        while quiet < 11:
            quiet = quiet + 1 if await self.bit(1) else 0
        while True:
            self.edge.clear()
            self.wake.clear()
            if self.rx and not self.queue:
                await First(self.edge.wait(), self.wake.wait())
                if self.rx and not self.queue:
                    continue
            try:
                await self.frame()
                if not await self.pause():
                    raise CanError("overload")
            except CanError as e:
                self.errors.append(str(e))
                await self.flag()

    async def frame(self):
        out = stuff(self.queue[0].bits()) if self.queue else None
        n = 0 if self.rx else 1     # hard sync on a start bit already there
        bits, run, last, i, need, bad = [], 0, None, 0, 99, False
        while True:
            v = out[i] if out else 1
            got = await self.bit(v, n)
            n = 0
            i += 1
            if out and got != v:
                k = len(bits)
                if v == 1 and 0 < k <= (32 if self.queue[0].ext else 12):
                    self.lost += 1
                    out = None
                else:
                    raise CanError("bit")
            if run == 5:
                if got == last:
                    raise CanError("stuff")
                run, last = 1, got
            else:
                bits.append(got)
                run = run + 1 if got == last else 1
                last = got
            if bits[0]:
                return              # only a glitch
            if len(bits) == 19 and not bits[13] or len(bits) == 39 and bits[13]:
                size = 0 if bits[32 if bits[13] else 12] else min(value(bits[-4:]), 8) * 8
                need = len(bits) + size + 15
            if len(bits) == need and run < 5:
                break
        good = crc15(bits[:-15]) == bits[-15:]
        if await self.bit(1) != 1:
            raise CanError("crc delimiter")
        ack = await self.bit(0 if good and not out else 1)
        if out and ack:
            raise CanError("ack")
        if await self.bit(1) != 1:
            raise CanError("ack delimiter")
        if not good:
            raise CanError("crc")
        for i in range(7):
            if await self.bit(1) != 1 and (out or i < 6):
                raise CanError("end of frame")
        if out:
            self.sent.append(self.queue.pop(0))
        else:
            self.got.append(self.parse(bits))

    @staticmethod
    def parse(bits):
        ext = bits[13] == 1
        ident = value(bits[1:12])
        at = 15
        if ext:
            ident = ident << 18 | value(bits[14:32])
            at = 35
        remote = bool(bits[32 if ext else 12])
        n = value(bits[at:at + 4])
        body = bits[at + 4:-15]
        return Frame(ident, [value(body[i:i + 8]) for i in range(0, len(body), 8)], ext, remote, n)

    async def pause(self):
        """intermission, false if it is cut short, a low third bit is a start bit"""
        for _ in range(2):
            if await self.bit(1) == 0:
                return False
        self.edge.clear()
        await First(Timer(self.tq * self.QUANTA, "ps"), self.edge.wait())
        return True

    async def flag(self):
        quiet = False
        while not quiet:
            for _ in range(6):
                await self.bit(0)
            while await self.bit(1) == 0:
                pass
            for _ in range(7):
                await self.bit(1)
            quiet = await self.pause()


async def play(node, bits):
    """send raw bits without any rules, return levels heard"""
    return [await node.bit(b) for b in bits]
