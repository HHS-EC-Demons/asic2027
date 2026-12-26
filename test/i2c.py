# SPDX-License-Identifier: Apache-2.0
"""outside i2c devices on an open drain bus"""

from cocotb.triggers import Timer


class Bus:
    """wired and of chip and outside devices, sampled every 20 ns"""

    def __init__(self, chip, scl=2, sda=3):
        self.chip, self.scl_n, self.sda_n = chip, scl, sda
        self.pull = {}
        self.scl = self.sda = 1

    def drive(self, who, scl=None, sda=None):
        a, b = self.pull.get(who, (1, 1))
        self.pull[who] = (a if scl is None else scl, b if sda is None else sda)

    async def run(self):
        while True:
            c, d = self.chip.uio_level(self.scl_n), self.chip.uio_level(self.sda_n)
            for a, b in self.pull.values():
                c, d = c & a, d & b
            if (c, d) != (self.scl, self.sda):
                self.scl, self.sda = c, d
                self.chip.set_uio(self.scl_n, c)
                self.chip.set_uio(self.sda_n, d)
            await Timer(20, "ns")


class Controller:
    def __init__(self, bus, khz):
        self.bus = bus
        self.q = round(250000 / khz)

    async def tick(self, n=1):
        await Timer(self.q * n, "ns")

    async def clock(self, sda):
        b = self.bus
        b.drive("ctrl", sda=sda)
        await self.tick()
        b.drive("ctrl", scl=1)
        await self.tick()
        while not b.scl:
            await Timer(20, "ns")
        v = b.sda
        await self.tick()
        b.drive("ctrl", scl=0)
        await self.tick()
        return v

    async def start(self):
        b = self.bus
        b.drive("ctrl", sda=1)
        await self.tick()
        b.drive("ctrl", scl=1)
        await self.tick(2)
        b.drive("ctrl", sda=0)
        await self.tick(2)
        b.drive("ctrl", scl=0)
        await self.tick()

    async def stop(self):
        b = self.bus
        b.drive("ctrl", sda=0)
        await self.tick()
        b.drive("ctrl", scl=1)
        await self.tick(2)
        b.drive("ctrl", sda=1)
        await self.tick(4)

    async def write(self, v):
        for i in reversed(range(8)):
            await self.clock((v >> i) & 1)
        return await self.clock(1) == 0

    async def read(self, ack):
        v = 0
        for _ in range(8):
            v = v << 1 | await self.clock(1)
        await self.clock(0 if ack else 1)
        return v


class Memory:
    """256 byte memory, optional clock stretch in ns after each byte"""

    def __init__(self, bus, addr, stretch=0):
        self.bus, self.addr, self.stretch = bus, addr, stretch
        self.mem = [(i * 7 + 3) & 255 for i in range(256)]
        self.ptr = 0
        self.stops = 0

    async def run(self):
        b = self.bus
        me = "mem"
        last = (b.scl, b.sda)
        state, bits, out, first = "idle", [], None, True
        while True:
            await Timer(20, "ns")
            c, d = b.scl, b.sda
            pc, pd = last
            last = (c, d)
            if c and pc and d != pd:
                b.drive(me, sda=1)
                if d:
                    self.stops += 1
                    state = "idle"
                else:
                    state, bits = "addr", []
                continue
            if c and not pc:
                if state in ("addr", "ptr", "data") and len(bits) < 8:
                    bits.append(d)
                elif state == "read" and len(bits) == 8:
                    if d:
                        state = "idle"
                    else:
                        bits.append(0)
            if pc and not c:
                if state in ("addr", "ptr", "data"):
                    if len(bits) == 8:
                        v = int("".join(map(str, bits)), 2)
                        bits.append(None)
                        ok = True
                        if state == "addr":
                            ok = v >> 1 == self.addr
                            rd = v & 1
                        elif state == "ptr":
                            self.ptr = v
                        else:
                            self.mem[self.ptr] = v
                            self.ptr = (self.ptr + 1) & 255
                        if not ok:
                            state = "idle"
                            continue
                        b.drive(me, sda=0)
                        if self.stretch:
                            b.drive(me, scl=0)
                            await Timer(self.stretch, "ns")
                            b.drive(me, scl=1)
                    elif len(bits) == 9:
                        b.drive(me, sda=1)
                        bits = []
                        if state == "addr":
                            state = "read" if rd else "ptr"
                        elif state == "ptr":
                            state = "data"
                if state == "read":
                    if len(bits) == 9 or not bits and out is None:
                        out, bits = self.mem[self.ptr], []
                        self.ptr = (self.ptr + 1) & 255
                    if len(bits) < 8:
                        b.drive(me, sda=(out >> (7 - len(bits))) & 1)
                        bits.append(1)
                    else:
                        b.drive(me, sda=1)
                else:
                    out = None
