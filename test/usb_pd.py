# SPDX-License-Identifier: Apache-2.0
"""outside usb power delivery port on a cc wire, times in us, a frame starts by pulling low"""

import zlib

from cocotb.triggers import First, Timer

from board import now
from pulse import us

CODE = [0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111,
        0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101]
SYNC1, SYNC2, SYNC3, RST1, RST2, EOP = 0b11000, 0b10001, 0b00110, 0b00111, 0b11001, 0b01101
SOP, CABLE, RESET = [SYNC1] * 3 + [SYNC2], [SYNC1, SYNC1, SYNC3, SYNC3], [RST1] * 3 + [RST2]
PREAMBLE = [0, 1] * 32
GOOD = 1


def header(kind, number, objects=0, source=0, host=0, revision=1):
    return objects << 12 | number << 9 | source << 8 | revision << 6 | host << 5 | kind


def symbols(words, spoil=0):
    """a header and objects of two words each, low byte and low half first, then their crc"""
    data = b"".join(w.to_bytes(2, "little") for w in words)
    data += (zlib.crc32(data) ^ spoil).to_bytes(4, "little")
    return [CODE[n] for b in data for n in (b & 15, b >> 4)] + [EOP]


def bits(syms):
    return [s >> i & 1 for s in syms for i in range(5)]


class Port:
    def __init__(self, board, rate=300):
        self.b, self.ui = board, 1e9 / rate       # ps
        self.end = 0

    async def say(self, words=(), start=SOP, spoil=0, cut=None):
        """each bit starts with an edge and a 1 has another one in its middle"""
        level, t = 1, now()

        async def flip(at):
            nonlocal level
            await Timer(max(1, round(at - now())), "ps")
            level ^= 1
            self.b.drive(0, level)

        body = bits(symbols(words, spoil)) if words else []
        for bit in (PREAMBLE + bits(start) + body)[:cut]:
            await flip(t)
            if bit:
                await flip(t + self.ui / 2)
            t += self.ui
        await flip(t)
        self.end = now()
        if level:
            await flip(t + self.ui)
        await us(2)
        self.b.drive(0, None)
        await self.b.until(0, 1)

    async def hear(self, limit=1500):
        """words of a next frame, or its four start symbols if nothing follows, or None after limit"""
        edges = []
        while True:
            t, wait = now(), 7 if edges else limit
            await First(self.b.moved[0].wait(), Timer(wait, "us"))
            if now() - t >= wait * 1000000:
                break
            edges.append(now())
            assert len(edges) > 1 or not self.b.level[0], "a frame starts low"
        if not edges:
            return None
        self.start, got, i = edges[0], [], 0
        half = 1e9 / 600
        gaps = [(b - a) / half for a, b in zip(edges, edges[1:])]
        while i < len(gaps):
            one = gaps[i] < 1.5
            if one and i + 1 == len(gaps):
                break
            assert all(abs(g - 2 + one) < 0.05 for g in gaps[i:i + 1 + one] if g != gaps[-1]), f"bit {len(got)}"
            got.append(int(one))
            i += 1 + one
        assert got[:64] == PREAMBLE
        syms = [sum(b << k for k, b in enumerate(got[i:i + 5])) for i in range(64, len(got) - 4, 5)]
        if syms[:4] != SOP:
            return syms[:4]
        syms = syms[4:syms.index(EOP)]
        v = [CODE.index(a) | CODE.index(b) << 4 for a, b in zip(syms[::2], syms[1::2])]
        words = [a | b << 8 for a, b in zip(v[::2], v[1::2])]
        assert symbols(words[:-2])[:-1] == syms and len(words) == 3 + (words[0] >> 12 & 7) * 2
        n = 64 + 20 + 5 * len(syms) + 5
        self.end = self.start + n * 2 * half
        await Timer(max(1, round(self.end + 23e6 - now())), "ps")
        assert not int(self.b.chip.dut.uio_oe.value) & 1, "wire is still driven"
        return words[:-2]
