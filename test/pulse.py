# SPDX-License-Identifier: Apache-2.0
"""outside wires for pulse tests, times in us and independent of chip clocks"""

import os
import re

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

from chip import ROOT, asm


def now():
    return get_sim_time("ps") / 1e6


async def us(t):
    if t > 0:
        await Timer(max(1, round(t * 1e6)), "ps")


def rewire(text, swaps):
    """swap wire names, or queues when keys are numbers"""
    text = re.sub(r"\b(push |pull \w+, )(\d+)\b", lambda m: f"{m[1]}{swaps.get(int(m[2]), m[2])}", text)
    words = "|".join(k for k in swaps if isinstance(k, str))
    return re.sub(rf"\b({words})\b", lambda m: swaps[m[0]], text) if words else text


async def start_all(c, *names, **defs):
    """put several programs in memory and start each, a name may come with swaps for rewire and constants of its own"""
    at = 0
    for name in names:
        name, swaps, own = (*name, {})[:3] if isinstance(name, tuple) else (name, {}, {})
        with open(os.path.join(ROOT, "programs", name + ".s")) as f:
            prog = asm.assemble("halt\n" * at + rewire(f.read(), swaps), name, defs | own)
        prog.code = prog.code[at:]
        await c.load(prog, at)
        await c.go(at)
        at += len(prog.code)
    return at


async def collect(c, q, n, every=100, limit=60000):
    """n words from a queue, looking once every so many us"""
    out, end = [], now() + limit
    while len(out) < n:
        v = (await c.pull(q))[0]
        if v is None:
            assert now() < end, f"queue {q} gave {len(out)} of {n} words, {out}"
            await us(every)
        else:
            out.append(v)
    return out


class Trace:
    """time and level of each change on one chip output"""

    def __init__(self, get, *signals):
        self.get, self.signals = get, signals
        self.edges = [(now(), get())]
        cocotb.start_soon(self.run())

    async def run(self):
        while True:
            await First(*(s.value_change for s in self.signals))
            t = now()
            await Timer(1, "ns")
            v = self.get()
            if v != self.edges[-1][1]:
                self.edges.append((t, v))

    def pulses(self, level):
        """start and length of each finished pulse at this level"""
        return [(a[0], b[0] - a[0]) for a, b in zip(self.edges, self.edges[1:]) if a[1] == level]


def trace_uo(c, bit):
    return Trace(lambda: c.uo(bit), c.dut.uo_out)


def trace_uio(c, bit):
    return Trace(lambda: c.uio_level(bit), c.dut.uio_out, c.dut.uio_oe)


class Line:
    """one open drain wire on uio with a pull up, shared by chip and outside devices"""

    def __init__(self, chip, bit=0, rise=0.2):
        self.c, self.bit, self.rise = chip, bit, rise
        self.low = set()
        self.level = 1
        self.due = None
        self.moved = Event()
        cocotb.start_soon(self.run())

    def pull(self, who, on=True):
        if on:
            self.low.add(who)
        else:
            self.low.discard(who)
        self.settle()

    def settle(self):
        if self.low or not self.c.uio_level(self.bit):
            self.due = None
            self.move(0)
        elif not self.level and self.due is None:
            self.due = now() + self.rise
            cocotb.start_soon(self.climb(self.due))

    async def climb(self, due):
        await us(self.rise)
        if self.due == due:
            self.due = None
            self.move(1)

    def move(self, v):
        if v != self.level:
            self.level = v
            self.c.set_uio(self.bit, v)
            self.moved.set()
            self.moved.clear()

    async def run(self):
        d = self.c.dut
        while True:
            await First(d.uio_out.value_change, d.uio_oe.value_change)
            await Timer(1, "ns")
            self.settle()

    async def wait(self, v, limit=None):
        """time when this wire reaches v, or None after limit"""
        end = None if limit is None else now() + limit
        while self.level != v:
            if end is None:
                await self.moved.wait()
            elif now() >= end:
                return None
            else:
                await First(self.moved.wait(), Timer(max(1, round((end - now()) * 1e6)), "ps"))
        return now()
