# SPDX-License-Identifier: Apache-2.0
"""outside lin nodes on a wired and bus, from lin 2.2a"""

import cocotb
from cocotb.triggers import Timer

import uart
from line import Line


def pid(n):
    b = [(n >> i) & 1 for i in range(6)]
    return n | (b[0] ^ b[1] ^ b[2] ^ b[4]) << 6 | (1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]) << 7


def checksum(data):
    s = 0
    for b in data:
        s += b
        if s > 255:
            s -= 255
    return 255 - s


class Bus:
    """chip sends on uo0 and hears on ui0 through a transceiver"""

    def __init__(self, chip, dut, delay_ns=4000):
        self.chip, self.delay = chip, delay_ns
        self.pull = {}
        self.line = Line(self.level, dut.uo_out)
        cocotb.start_soon(self.run(dut))

    def level(self):
        return min([self.chip.uo(0), *self.pull.values()])

    def drive(self, who, v):
        self.pull[who] = v
        self.settle()

    def settle(self):
        old = self.line.levels[-1]
        self.line.note()
        if self.line.levels[-1] != old:
            cocotb.start_soon(self.hear(self.line.levels[-1]))

    async def hear(self, v):
        await Timer(self.delay, "ns")
        self.chip.set_ui(0, v)

    async def run(self, dut):
        while True:
            await dut.uo_out.value_change
            self.settle()


class Node:
    def __init__(self, bus, baud, name="node"):
        self.bus, self.baud, self.name = bus, baud, name

    async def bits(self, n):
        await Timer(round(n * 1e12 / self.baud), "ps")

    def set(self, v):
        self.bus.drive(self.name, v)

    async def send(self, data, flaw=None):
        await uart.send_any(self.set, data, self.baud, flaw=flaw)

    async def header(self, n, low=13, high=1, flip=0):
        self.set(0)
        await self.bits(low)
        self.set(1)
        await self.bits(high)
        await self.send([0x55, pid(n) ^ flip])

    async def heard_header(self):
        """wait for a break of 11 bits or more, then sync and id"""
        lvl, low = self.bus.level, 0
        while not (lvl() and low >= 11 * 16):
            low = 0 if lvl() else low + 1
            await self.bits(1 / 16)
        sync, n = await uart.receive(lvl, 2, self.baud)
        assert sync == 0x55 and n == pid(n & 63)
        await self.bits(0.5)
        return n
