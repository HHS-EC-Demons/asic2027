# SPDX-License-Identifier: Apache-2.0
"""outside controller for a spi flash, as in common 25 series data sheets"""

from cocotb.triggers import Timer

from board import now

CS, MOSI, MISO, SCK = 0, 1, 2, 3


class Controller:
    """sends on falling edges, reads on rising ones, and wants data 3 ns before that"""

    def __init__(self, board, mhz, mode=0):
        self.b, self.mode = board, mode
        self.half = round(500000 / mhz)
        self.setup = 250_000            # ps from select to first clock
        self.gap = 1_500_000            # ps between frames
        self.loose = False              # a broken rule gives None in place of an error
        self.missed = False
        board.drive(CS, 1, "ctrl")
        board.drive(SCK, mode >> 1, "ctrl")
        board.drive(MOSI, 1, "ctrl")

    def driven(self):
        return int(self.b.chip.dut.uio_oe.value) >> MISO & 1

    def rule(self, ok, what):
        assert ok or self.loose, what
        self.missed = self.missed or not ok

    async def bit(self, v, read, quiet=True):
        b = self.b
        b.drive(SCK, 0, "ctrl")
        b.drive(MOSI, v, "ctrl")
        await Timer(self.half, "ps")
        got = b.level[MISO]
        if read:
            self.rule(now() - b.since[MISO] >= 3000, "miso moved within 3 ns before a rising edge")
            self.rule(self.driven(), "miso is not driven")
        elif quiet:
            self.rule(not self.driven(), "miso driven before a reply")
        b.drive(SCK, 1, "ctrl")
        await Timer(self.half, "ps")
        return got

    async def frame(self, send, n=0, bits=0):
        """sends bytes, then some extra bits, then reads n bytes"""
        b, out = self.b, []
        self.missed = False
        b.drive(CS, 0, "ctrl")
        await Timer(max(self.setup - self.half, 1000), "ps")
        for at, v in enumerate(send):
            # miso may do anything in a dummy byte
            quiet = send[0] != 0x0B or at < 4
            for i in reversed(range(8)):
                await self.bit(v >> i & 1, False, quiet)
        for _ in range(bits):
            await self.bit(1, False)
        for _ in range(n):
            v = 0
            for i in range(8):
                v = v << 1 | await self.bit(i & 1, True)
            out.append(v)
        b.drive(SCK, self.mode >> 1, "ctrl")
        await Timer(self.half, "ps")
        b.drive(CS, 1, "ctrl")
        await Timer(100_000, "ps")
        self.rule(not self.driven(), "miso still driven 100 ns after select rose")
        await Timer(self.gap - 100_000, "ps")
        return None if self.missed else out
