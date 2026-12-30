# SPDX-License-Identifier: Apache-2.0
"""outside spi devices"""

from cocotb.triggers import Timer


class Target:
    """answers each byte with the next one from reply, keeps what it hears"""

    def __init__(self, cs, sck, mosi, miso, mode, reply):
        self.cs, self.sck, self.mosi, self.miso = cs, sck, mosi, miso
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.reply = list(reply)
        self.heard = []
        self.frames = 0

    async def run(self):
        while True:
            while self.cs():
                await Timer(5, "ns")
            self.frames += 1
            assert self.sck() == self.cpol, "sck idles at a wrong level"
            await self.frame()

    async def frame(self):
        got = []
        out = 0
        nbits = 0

        def load():
            nonlocal out
            out = self.reply.pop(0) if self.reply else 0

        load()
        if not self.cpha:
            self.miso(out >> 7)
        last = self.sck()
        while not self.cs():
            now = self.sck()
            if now != last:
                last = now
                lead = now != self.cpol
                if lead != bool(self.cpha):
                    got.append(self.mosi())
                    nbits += 1
                    if nbits % 8 == 0:
                        self.heard.append(int("".join(map(str, got)), 2))
                        got = []
                        load()
                        if self.cpha:
                            pass
                elif self.cpha or nbits:
                    self.miso((out >> (7 - nbits % 8)) & 1)
            await Timer(5, "ns")
        assert not got, "frame ended inside a byte"


async def transfer(chip, data, half_ns=500, mode=0):
    """controller on uio wires, cs 0, mosi 1, miso 2, sck 3
    some controllers read miso late, so a target has to hold each bit until sck moves for a next one"""
    out, cpol, cpha = [], mode >> 1, mode & 1
    chip.set_uio(0, 0)
    await Timer(half_ns, "ns")
    for b in data:
        v = 0
        for i in reversed(range(8)):
            if cpha:
                chip.set_uio(3, 1 - cpol)
            chip.set_uio(1, (b >> i) & 1)
            await Timer(half_ns, "ns")
            v = v << 1 | chip.uio_level(2)
            chip.set_uio(3, cpol if cpha else 1 - cpol)
            await Timer(half_ns, "ns")
            assert chip.uio_level(2) == v & 1, "miso moved too soon"
            if not cpha:
                chip.set_uio(3, cpol)
        out.append(v)
    await Timer(half_ns, "ns")
    chip.set_uio(0, 1)
    await Timer(half_ns * 2, "ns")
    return out
