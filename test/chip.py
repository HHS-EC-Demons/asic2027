# SPDX-License-Identifier: Apache-2.0
"""host side of the chip for cocotb tests"""

import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import asm  # noqa: E402

GATES = os.environ.get("GATES") == "yes"    # a finished layout has no names inside
SETTLE = 1000 if os.environ.get("CORNER") else 1    # ps, two pins move up to 0.6 ns apart once gates have delays
CLK_PS = 16666
MHZ = 60


def program(name, **defs):
    path = os.path.join(ROOT, "programs", name + ".s")
    if not os.path.exists(path):        # written only to compare
        path = os.path.join(ROOT, "bench", name + ".s")
    with open(path) as f:
        return asm.assemble(f.read(), name, defs)


class Chip:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00111111
        self.uio = 0xFF
        self.half = int(os.environ.get("HOST") or 4)  # clocks from one edge of sck to a next, 2 at most rate

    def put(self):
        self.dut.ui_in.value = self.ui
        self.dut.uio_in.value = self.uio

    def set_ui(self, bit, v):
        self.ui = self.ui & ~(1 << bit) | (int(v) << bit)
        self.dut.ui_in.value = self.ui

    def set_uio(self, bit, v):
        self.uio = self.uio & ~(1 << bit) | (int(v) << bit)
        self.dut.uio_in.value = self.uio

    def uo(self, bit):
        return (int(self.dut.uo_out.value) >> bit) & 1

    def uio_level(self, bit, pull=1):
        """level on a bidirectional wire, with a pull up when released"""
        oe = (int(self.dut.uio_oe.value) >> bit) & 1
        out = (int(self.dut.uio_out.value) >> bit) & 1
        return out if oe else pull

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, CLK_PS, "ps").start())
        self.dut.ena.value = 1
        self.put()
        self.dut.rst_n.value = 0
        await ClockCycles(self.dut.clk, 10)
        self.dut.rst_n.value = 1
        await ClockCycles(self.dut.clk, 10)

    def worn(self):
        """random bits in data memory, and in registers which a start leaves alone, as on a real chip in use"""
        core, r = self.dut.user_project.u_core, random.Random(1)
        for word in core.u_dmem.ram.i_SRAM_1P_behavioral_bm_bist.memory:
            word.value = r.getrandbits(16)
        for i in range(asm.SLOTS):
            for name, bits in {"y": 16, "z": 16, "p": 16, "q": 16, "h": 9}.items():
                getattr(core.slot[i].t, name).value = r.getrandbits(bits)

    async def cycles(self, n):
        await ClockCycles(self.dut.clk, n)

    # ---- spi frames, sck on ui7, mosi on ui6, cs on ui5, miso on uo7 ----
    async def bits(self, value, n):
        got = 0
        for i in reversed(range(n)):
            self.set_ui(6, (value >> i) & 1)
            await self.cycles(self.half)
            got = got << 1 | self.uo(7)
            self.set_ui(7, 1)
            await self.cycles(self.half)
            self.set_ui(7, 0)
        return got

    async def frame(self, cmd, arg=0, addr=None, words=(), read=0):
        self.set_ui(5, 0)
        await self.cycles(self.half)
        await self.bits(cmd << 4 | arg, 8)
        if addr is not None:
            await self.bits(addr, 16)
        for w in words:
            await self.bits(w, 16)
        out = []
        for _ in range(read):
            ok = await self.bits(0, 8)
            assert ok < 2, "a bit is set before a word starts"
            v = await self.bits(0, 16)
            assert ok or not v, "a word without a flag has to be 0"
            out.append(v if ok else None)
        await self.cycles(self.half)
        self.set_ui(5, 1)
        await self.cycles(self.half * 2)
        return out

    async def load(self, prog, at=0):
        halves = []
        for w in prog.code:
            halves += [w & 0xFFFF, w >> 16]
        await self.frame(1, addr=at * 2, words=halves)
        for k, v in prog.data.items():
            await self.frame(2, addr=k, words=[v])

    async def go(self, pc=0):
        await self.frame(6, words=[pc])
        await self.cycles(200)

    async def run(self, name, **defs):
        prog = program(name, **defs)
        await self.load(prog)
        await self.go(0)
        return prog

    async def write(self, addr, words):
        await self.frame(2, addr=addr, words=words)

    async def read(self, addr, n=1):
        return await self.frame(3, addr=addr, read=n)

    async def push(self, q, words):
        await self.frame(4, q, words=words)

    async def pull(self, q, n=1):
        return await self.frame(5, q, read=n)

    async def stop(self, mask=0xFFFF):
        await self.frame(7, words=[mask])

    async def tape(self):
        v = (await self.frame(8, read=7))[6]
        assert v < 1 << 12
        return {"head": v & 511, "ok": v >> 9 & 1, "live": v >> 10 & 1, "lost": v >> 11 & 1}

    async def status(self):
        v = await self.frame(8, read=6)
        return dict(zip(["alive", "solo", "late", "queues", "irq", "version"], v))

    async def reg(self, tid, first, n=1):
        return await self.frame(9, tid, addr=first, read=n)

    def polls(self, n):
        """as many looks as a host at a rate of its own has time for while one at 7.5 mbit/s looks n times"""
        return range(n * 4 // self.half)

    async def drain(self, q, n, tries=1000):
        """wait for n words from a queue"""
        out = []
        for _ in self.polls(tries):
            if len(out) == n:
                return out
            v = (await self.pull(q, 1))[0]
            if v is not None:
                out.append(v)
        raise AssertionError(f"queue {q} gave {len(out)} of {n} words, {out}")


async def fresh(dut, worn=True):
    c = Chip(dut)
    await c.start()
    if worn and not GATES:      # gates have no names inside, and unknown bits in their memory
        c.worn()
        await c.cycles(1)
    return c


async def edge(dut):
    await RisingEdge(dut.clk)
