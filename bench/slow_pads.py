# SPDX-License-Identifier: Apache-2.0
"""a board whose chip has slow pads, each level takes some ps out of a chip and into one"""

import cocotb
from cocotb.triggers import First, Timer

from board import UI, UO, Board, now


class Pads(Board):
    def __init__(self, chip, ps=0):
        super().__init__(chip)
        self.ps = ps
        self.outs = 0, 0, 0

    def look(self):
        d = self.chip.dut
        return int(d.uio_oe.value), int(d.uio_out.value), int(d.uo_out.value)

    async def run(self):
        d = self.chip.dut
        self.outs = self.look()
        self.settle()
        cocotb.start_soon(self.outside())
        while True:
            await First(d.uio_out.value_change, d.uio_oe.value_change, d.uo_out.value_change)
            await Timer(1, "ps")
            cocotb.start_soon(self.leave(self.look()))

    async def outside(self):
        while True:
            await self.poke.wait()
            self.poke.clear()
            await Timer(1, "ps")
            self.settle()

    async def leave(self, outs):
        if self.ps:
            await Timer(self.ps, "ps")
        self.outs = outs
        self.settle()

    async def enter(self, w, v):
        if self.ps:
            await Timer(self.ps, "ps")
        if w < 8:
            self.chip.set_uio(w, v)
        else:
            self.chip.set_ui(w - UI, v)

    def settle(self):
        oe, out, uo = self.outs
        for w in range(32):
            by = [v for v in self.held[w].values() if v is not None]
            if w < 8 and oe >> w & 1:
                by.append(out >> w & 1)
            elif UO <= w < UI:
                by.append(uo >> (w - UO) & 1)
            if len(set(by)) > 1:
                self.clashes.append((now(), w))
            v = min(by) if by else self.pull[w]
            if v != self.level[w]:
                self.level[w] = v
                self.since[w] = now()
                if w < 8 or UI <= w < 21:
                    cocotb.start_soon(self.enter(w, v))
                self.moved[w].set()
                self.moved[w].clear()
