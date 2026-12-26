# SPDX-License-Identifier: Apache-2.0
"""sd card in spi mode, cs 0, mosi 1, miso 2, sck 3, follows part 1 of the physical layer specification"""

from cocotb.triggers import First, Timer

from board import now

CS, MOSI, MISO, SCK = 0, 1, 2, 3


def crc(data, poly, width):
    """high bit first, starts at 0"""
    c = 0
    for v in data:
        for i in reversed(range(8)):
            c <<= 1
            if (c >> width & 1) ^ (v >> i & 1):
                c ^= poly
            c &= (1 << width) - 1
    return c


class Over(Exception):
    """select rose"""


class Card:
    def __init__(self, board, blocks=True, tries=2):
        self.b = board
        self.blocks = blocks        # counts in blocks of 512 bytes, or in bytes
        self.tries = tries          # start up commands before it is ready
        self.idle = True
        self.check = False          # checks every command once this is on
        self.special = False
        self.early = 0              # clocks before first select
        self.edge = 0
        self.fastest = 10**12
        self.heard = []
        self.spoil = 0              # flips bits of a data check word
        self.quiet = False          # never sends data

    def data(self, block):
        return [(block * 7 + i * 13 + (i >> 8)) & 255 for i in range(512)]

    async def run(self):
        b = self.b
        while b.level[CS]:
            await First(b.moved[SCK].wait(), b.moved[CS].wait())
            if b.since[SCK] == now() and b.level[SCK]:
                assert b.level[MOSI], "mosi must stay high before first select"
                self.early += 1
        assert self.early >= 74, "too few clocks before first select"
        while True:
            await b.until(CS, 0)
            assert b.level[SCK] == 0
            try:
                while True:
                    await self.command()
            except Over:
                pass
            b.drive(MISO, None, "card")

    async def bit(self, out):
        """moves miso 14 ns after sck falls, reads mosi as sck rises"""
        b = self.b
        b.drive(MISO, out, "card")
        while True:
            await First(b.moved[SCK].wait(), b.moved[CS].wait())
            if b.level[CS]:
                raise Over
            if b.level[SCK]:
                break
        t = now()
        if self.idle:
            assert t - self.edge >= 2_499_000, "over 400 kHz before start up"
        self.fastest = min(self.fastest, t - self.edge)
        self.edge = t
        b.still(MOSI, 5)
        v = b.level[MOSI]
        while b.level[SCK]:
            await First(b.moved[SCK].wait(), b.moved[CS].wait())
            if b.level[CS]:
                raise Over
        assert now() - t >= (100_000 if self.idle else 10_000)
        await Timer(14, "ns")
        return v

    async def byte(self, out=0xFF):
        v = 0
        for i in reversed(range(8)):
            v = v << 1 | await self.bit(out >> i & 1)
        return v

    async def command(self):
        first = await self.byte()
        if first == 0xFF:
            return
        assert first >> 6 == 1, "no command here"
        rest = [await self.byte() for _ in range(5)]
        n, arg = first & 63, int.from_bytes(bytes(rest[:4]), "big")
        self.heard.append((n, arg))
        special, self.special = self.special, False
        good = rest[4] == crc([first] + rest[:4], 0x09, 7) << 1 | 1
        if self.check or n in (0, 8):
            assert good, "wrong check bits in a command"
        await self.byte()
        out = []
        if n == 0:
            self.idle = True
        elif n == 8:
            out = [0, 0, arg >> 8 & 15, arg & 255]
        elif n == 59:
            self.check = bool(arg & 1)
        elif n == 55:
            self.special = True
        elif n == 41 and special:
            assert not self.blocks or arg >> 30 & 1, "host must accept large cards"
            self.tries -= 1
            self.idle = self.tries > 0
        elif n == 58:
            out = [0x80 | self.blocks << 6, 0xFF, 0x80, 0]
        elif n == 17 and not self.idle:
            return await self.block(arg)
        else:
            return await self.byte(4 | self.idle)
        for v in [int(self.idle)] + out:
            await self.byte(v)

    async def block(self, arg):
        at = arg if self.blocks else arg // 512
        if (not self.blocks and arg % 512) or at >= 1 << 22:
            return await self.byte(0x40)
        await self.byte(0)
        for _ in range(5):
            await self.byte()
        if self.quiet:
            return await self.byte(0x08)
        data = self.data(at)
        check = crc(data, 0x1021, 16) ^ self.spoil
        for v in [0xFE] + data + [check >> 8, check & 255]:
            await self.byte(v)
