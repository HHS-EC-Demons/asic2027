# SPDX-License-Identifier: Apache-2.0
"""wires between a chip and outside devices, each change moves at its own time in ps"""

from cocotb.simtime import get_sim_time
from cocotb.triggers import Event, First, Timer

UO, UI = 8, 16


def now():
    return round(get_sim_time("ps"))


class Board:
    """wires 0 to 7 are uio, 8 to 13 are uo, 16 to 20 are ui, and a wire nobody drives reads its pull"""

    def __init__(self, chip):
        self.chip = chip
        self.level = [1] * 24
        self.pull = [1] * 24
        self.since = [0] * 24
        self.held = [{} for _ in range(24)]
        self.moved = [Event() for _ in range(24)]
        self.poke = Event()
        self.clashes = []

    def drive(self, wire, v, who="out"):
        """v is 0, 1, or None to let go"""
        if self.held[wire].get(who) != v:
            self.held[wire][who] = v
            self.poke.set()

    async def run(self):
        d = self.chip.dut
        self.settle()
        while True:
            await First(d.uio_out.value_change, d.uio_oe.value_change, d.uo_out.value_change,
                        self.poke.wait())
            self.poke.clear()
            await Timer(1, "ps")
            self.settle()

    def settle(self):
        d = self.chip.dut
        oe, out, uo = int(d.uio_oe.value), int(d.uio_out.value), int(d.uo_out.value)
        for w in range(21):
            by = [v for v in self.held[w].values() if v is not None]
            if w < 8 and oe >> w & 1:
                by.append(out >> w & 1)
            elif 8 <= w < 16:
                by.append(uo >> (w - 8) & 1)
            if len(set(by)) > 1:
                self.clashes.append((now(), w))
            v = min(by) if by else self.pull[w]
            if v != self.level[w]:
                self.level[w] = v
                self.since[w] = now()
                if w < 8:
                    self.chip.set_uio(w, v)
                elif w >= UI:
                    self.chip.set_ui(w - UI, v)
                self.moved[w].set()
                self.moved[w].clear()

    async def change(self, wire):
        await self.moved[wire].wait()

    async def to(self, wire, v):
        """next change to v"""
        while True:
            await self.moved[wire].wait()
            if self.level[wire] == v:
                return

    async def rise(self, wire):
        await self.to(wire, 1)

    async def fall(self, wire):
        await self.to(wire, 0)

    async def until(self, wire, v):
        while self.level[wire] != v:
            await self.moved[wire].wait()

    def still(self, wire, ns):
        """setup time, a wire has not moved for this long"""
        assert now() - self.since[wire] >= ns * 1000, f"wire {wire} moved within {ns} ns"
