# SPDX-License-Identifier: Apache-2.0
"""outside 1-wire devices, timed from ds18b20 and ds2431 data sheets"""

from pulse import now, us


class Reset(Exception):
    pass


def crc8(data):
    """x8 + x5 + x4 + 1, low bit first"""
    c = 0
    for b in data:
        for i in range(8):
            c = c >> 1 ^ (0x8C if (c ^ b >> i) & 1 else 0)
    return c


def rom(family, serial):
    data = [family] + list(serial.to_bytes(6, "little"))
    return data + [crc8(data)]


# sample, hold a 0, presence delay and presence length, at both ends of each allowed range
SLOW_EARLY = (15, 15, 15, 60)
SLOW_LATE = (60, 45, 60, 240)
FAST_EARLY = (2, 2, 2, 8)
FAST_LATE = (6, 5, 6, 24)


class Device:
    """ds18b20, or any device with only a rom, overdrive if fast is given"""

    def __init__(self, line, rom, slow=SLOW_EARLY, fast=None, thermometer=False):
        self.line, self.rom, self.slow, self.fast = line, rom, slow, fast
        self.t = slow
        self.thermometer = thermometer
        self.temp = 0x0191
        self.pad = [0x50, 0x05, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
        self.resets = self.picked = 0

    async def slot(self, bit=1):
        """one time slot, drives a 0 if bit is 0, returns level at its sample time"""
        w, start = self.line, await self.line.wait(0)
        sample, hold = self.t[:2]
        if not bit:
            w.pull(self)
            await us(hold)
            w.pull(self, False)
        await us(start + sample - now())
        v = w.level
        limit = 120 if self.t is self.slow else 16
        if await w.wait(1, start + limit + 1 - now()) is None:
            await w.wait(1)
            raise Reset(now() - start)
        return v

    async def byte(self):
        return sum([await self.slot() << i for i in range(8)])

    async def send(self, data):
        for b in data:
            for i in range(8):
                await self.slot(b >> i & 1)

    async def run(self):
        low = None
        while True:
            try:
                if low is None:
                    await self.slot()
                else:
                    await self.present(low)
                    low = None
                    await self.talk()
            except Reset as r:
                low = r.args[0]

    async def present(self, low):
        if low >= 480:
            self.t = self.slow
        assert (480 <= low <= 640) if self.t is self.slow else (48 <= low <= 80), f"reset {low} us"
        self.resets += 1
        await us(self.t[2])
        self.line.pull(self)
        await us(self.t[3])
        self.line.pull(self, False)
        await self.line.wait(1)

    async def talk(self):
        cmd = await self.byte()
        if cmd == 0x33:
            await self.send(self.rom)
        elif cmd == 0x55:
            for b in self.rom:
                if await self.byte() != b:
                    return
        elif cmd == 0xF0:
            for b in self.rom:
                for i in range(8):
                    v = b >> i & 1
                    await self.slot(v)
                    await self.slot(1 - v)
                    if await self.slot() != v:
                        return
        elif cmd == 0x3C and self.fast:
            self.t = self.fast
        elif cmd != 0xCC:
            return
        self.picked += 1
        if self.thermometer:
            await self.function()

    async def function(self):
        cmd = await self.byte()
        if cmd == 0x44:
            self.pad[0:2] = self.temp.to_bytes(2, "little")
        elif cmd == 0x4E:
            for i in (2, 3, 4):
                self.pad[i] = await self.byte()
        elif cmd == 0xBE:
            await self.send(self.pad + [crc8(self.pad)])


# lengths a controller may use, for a 1 or a read, a 0, a reset, then least rest after a reset,
# least slot and least recovery
RULES = {"slow": ((1, 15), (60, 120), (480, 640), 480, 65, 5),
         "fast": ((1, 2), (6, 15.5), (48, 80), 48, 8, 2)}


def check_slots(lows, speed):
    """every low pulse from a controller has to be a legal slot or reset"""
    one, zero, reset, rest, slot, gap = RULES[speed]
    for (t, w), (after, _) in zip(lows, lows[1:] + [(1e9, 0)]):
        assert any(a <= w <= b for a, b in (one, zero, reset)), f"low for {w} us at {t}"
        if w >= reset[0]:
            assert after - t - w >= rest, f"slot too soon after a reset at {t}"
        else:
            assert after - t >= slot and after - t - w >= gap, f"slot too short at {t}"


class Controller:
    """low time of a 1 and of a 0, whole slot and sample time"""

    def __init__(self, line, one=6, zero=60, slot=70, sample=15):
        self.line = line
        self.one, self.zero, self.length, self.sample = one, zero, slot, sample

    async def reset(self, low=480):
        w = self.line
        w.pull(self)
        await us(low)
        w.pull(self, False)
        up = await w.wait(1)
        down = await w.wait(0, 100)
        if down is None:
            return False
        end = await w.wait(1)
        assert 15 <= down - up <= 60 and 60 <= end - down <= 240, "presence outside its limits"
        await us(up + 480 - now())
        return True

    async def bit(self, v=1):
        w, start = self.line, now()
        w.pull(self)
        await us(self.one if v else self.zero)
        w.pull(self, False)
        await us(start + self.sample - now())
        got = w.level
        await us(start + self.length - now())
        assert w.level, "wire still low at end of a slot"
        return got

    async def write(self, data):
        for b in data:
            for i in range(8):
                await self.bit(b >> i & 1)

    async def read(self, n):
        return [sum([await self.bit() << i for i in range(8)]) for _ in range(n)]

    async def search(self):
        """every rom on this wire, by dallas search"""
        found, last = [], 0
        while True:
            assert await self.reset()
            await self.write([0xF0])
            old, bits, zero = found[-1] if found else [], [], 0
            for i in range(1, 65):
                a, b = await self.bit(), await self.bit()
                assert not (a and b), "nobody answered"
                if a == b:
                    a = old[i - 1] if i < last else int(i == last)
                    if not a:
                        zero = i
                bits.append(a)
                await self.bit(a)
            found.append(bits)
            last = zero
            if not last:
                return [[sum(r[j * 8 + i] << i for i in range(8)) for j in range(8)] for r in found]
