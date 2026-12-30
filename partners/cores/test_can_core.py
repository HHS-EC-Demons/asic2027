# SPDX-License-Identifier: Apache-2.0
"""our chip beside a can controller of opencores.org, whose registers follow philips' sja1000"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Lock, Timer

import can
from can import Frame
from chip import fresh
from test_can import KBIT, heard, result, words

TIMING = {1000: (0x00, 0x14), 500: (0x00, 0x1C), 250: (0x01, 0x1C), 125: (0x03, 0x1C)}      # as usual with 16 MHz
STATUS, TIMING0, CODE, MASK, FRAME, DIVIDER = 2, 6, 16, 20, 16, 31


class Controller:
    """its driver, over an 8 bit bus with shared address and data"""

    def __init__(self, dut, bus, kbit, error):
        self.dut, self.timing, self.turn, self.got = dut, TIMING[kbit], Lock(), []
        cocotb.start_soon(Clock(dut.other_clk, 2 * round(31250 * (1 + error)), "ps").start())
        dut.rx.value = 1

        def hear(level):
            dut.rx.value = level
        self.drive = bus.attach(hear)

    async def start(self):
        d = self.dut
        for wire in (d.ale, d.rd, d.wr, d.held, d.put):
            wire.value = 0
        d.other_rst.value = 1
        for _ in range(5):
            await FallingEdge(d.other_clk)
        d.other_rst.value = 0
        await self.write(DIVIDER, 0x80)     # frames with 11 and 29 bit ids
        for i in range(2):
            await self.write(TIMING0 + i, self.timing[i])
        for i in range(4):                  # takes every id
            await self.write(CODE + i, 0)
            await self.write(MASK + i, 0xFF)
        await self.write(0, 0)
        cocotb.start_soon(self.talk())
        cocotb.start_soon(self.listen())

    async def talk(self):
        while True:
            await self.dut.tx.value_change
            self.drive(int(self.dut.tx.value))

    async def address(self, at):
        d = self.dut
        await FallingEdge(d.other_clk)
        d.put.value, d.held.value, d.ale.value = at, 1, 1
        await FallingEdge(d.other_clk)
        d.ale.value = 0

    async def write(self, at, v):
        async with self.turn:
            d = self.dut
            await self.address(at)
            d.put.value, d.wr.value = v, 1
            await FallingEdge(d.other_clk)
            await FallingEdge(d.other_clk)
            d.wr.value, d.held.value = 0, 0

    async def read(self, at):
        async with self.turn:
            d = self.dut
            await self.address(at)
            d.held.value, d.rd.value = 0, 1
            await FallingEdge(d.other_clk)
            await FallingEdge(d.other_clk)
            v = int(d.port.value)
            d.rd.value = 0
            return v

    async def send(self, f):
        while not await self.read(STATUS) & 4:
            await Timer(5, "us")
        ident = (f.ident << 3).to_bytes(4, "big") if f.ext else (f.ident << 5).to_bytes(2, "big")
        for i, v in enumerate([f.ext << 7 | f.remote << 6 | f.length, *ident, *f.data]):
            await self.write(FRAME + i, v)
        await self.write(1, 1)

    async def listen(self):
        while True:
            await Timer(5, "us")
            if not await self.read(STATUS) & 1:
                continue
            head = await self.read(FRAME)
            ext, remote, length = bool(head & 0x80), bool(head & 0x40), head & 15
            wide = 4 if ext else 2
            raw = [await self.read(FRAME + 1 + i) for i in range(wide + (0 if remote else min(length, 8)))]
            await self.write(1, 4)
            ident = int.from_bytes(raw[:wide], "big") >> (3 if ext else 5)
            self.got.append(Frame(ident, raw[wide:], ext, remote, length))

    async def errors(self):
        """its counters, 128 or more means trouble"""
        return [await self.read(14), await self.read(15)]
