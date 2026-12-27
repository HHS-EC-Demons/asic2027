# SPDX-License-Identifier: Apache-2.0
"""outside j1850 vpw bus and node, times in us at 10.4 kbit/s after sae j1850"""

import cocotb

from pulse import now, us

# short, long and start of frame as a node may send them
NORMAL, SHORTEST, LONGEST = (64, 128, 200), (49, 112, 182), (79, 145, 218)
# and as a node has to accept them
NARROW, WIDE = (35, 98, 165), (95, 162, 237)


def crc8(data):
    """x8 + x4 + x3 + x2 + 1 from ones, sent inverted"""
    r = 0xFF
    for b in data:
        r ^= b
        for _ in range(8):
            r = (r << 1 ^ (0x1D if r & 0x80 else 0)) & 0xFF
    return r ^ 0xFF


def to_bits(data):
    return [b >> i & 1 for b in data for i in reversed(range(8))]


class Bus:
    """active while any node drives, and a chip hears each change some us later"""

    def __init__(self, c, speed=1, lag=8):
        self.c, self.speed, self.lag = c, speed, lag / speed
        self.mine = self.level = 0
        self.edges = [(now(), 0)]
        cocotb.start_soon(self.run())

    async def run(self):
        while True:
            await self.c.dut.uo_out.value_change
            await us(0.001)
            self.settle()

    def settle(self):
        v = self.mine | self.c.uo(0)
        if v != self.level:
            self.level = v
            self.edges.append((now(), v))
            cocotb.start_soon(self.hear(v))

    async def hear(self, v):
        await us(self.lag)
        self.c.set_ui(0, v)

    async def hold(self, v, t, until=None):
        """drive a level for some time, True if this bus reached another level before"""
        self.mine = v
        self.settle()
        end = now() + t / self.speed
        while self.level != until:
            if now() >= end:
                return False
            await us(min(0.5, end - now()))
        return True

    async def quiet(self, t):
        while self.level or now() - self.edges[-1][0] < t / self.speed:
            await us(0.5)

    async def start(self, sof=200):
        await self.hold(1, sof)
        await self.hold(0, 40, until=0)

    async def pulses(self, bits, times=NORMAL):
        """bits after a start of frame, False once another node wins"""
        short, long, _ = times
        for i, bit in enumerate(bits):
            if i % 2:                                       # active, so a longer pulse wins
                w = short if bit else long
                await self.hold(1, w)
                if not await self.hold(0, (96 if bit else 163) - w, until=0):
                    return False
            elif await self.hold(0, long if bit else short, until=1):
                w = (now() - self.edges[-2][0]) * self.speed
                if bit and w < 96:                          # passive, so a shorter one wins
                    return False
        return True

    async def send(self, data, times=NORMAL, crc=None, idle=300):
        """one frame after some quiet, or beside a frame of another node"""
        if idle:
            await self.quiet(idle)
        while not idle and not self.level:
            await us(0.5)
        await self.start(times[2])
        return await self.pulses(to_bits(data + [crc8(data) if crc is None else crc]), times)


def frames(edges, speed, short=(49, 79), long=(112, 145)):
    """bytes of each frame, every pulse within its limits"""
    out = []
    for (t, v), (after, _) in zip(edges, edges[1:] + [(now(), 0)]):
        w = (after - t) * speed
        if v and 182 <= w <= 237:
            out.append([])
        elif v or w <= 280:
            assert short[0] <= w <= short[1] or long[0] <= w <= long[1], f"pulse of {w} us"
            out[-1].append(v ^ (w > short[1]))
    assert all(len(f) % 8 == 0 for f in out)
    return [[int("".join(map(str, f[i:i + 8])), 2) for i in range(0, len(f), 8)] for f in out]
