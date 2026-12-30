# SPDX-License-Identifier: Apache-2.0
"""our chip beside a usb host and a usb device of opencores.org, both at bit level, with our software for their registers"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Lock, RisingEdge, Timer

from chip import fresh
from test_usb import CONFIG, DEVICE, KEYS
from test_usb_host import ASKED, REPORT, REPORTS, setup_steps
from test_usb_host import CONFIG as MOUSE_CONFIG
from test_usb_host import MOUSE

SETUP, IN, OUT0, OUT1 = range(4)
BAD, NAK, STALL, ACK, ODD = 0x0F, 0x10, 0x20, 0x40, 0x80       # bits of a transaction's status


class Registers:
    """an 8 bit wishbone bus to one of both"""

    def __init__(self, dut, who, turn):
        self.dut, self.turn = dut, turn
        self.strobe, self.data, self.ack = (getattr(dut, f"{who}_{name}") for name in ("stb", "data", "ack"))
        self.strobe.value = 0

    async def cycle(self, at, we, give=0):
        d = self.dut
        async with self.turn:
            await RisingEdge(d.other_clk)
            d.at.value, d.we.value, d.give.value, self.strobe.value = at, we, give, 1
            while True:
                await RisingEdge(d.other_clk)
                if int(self.ack.value):
                    v = 0 if we else int(self.data.value)
                    self.strobe.value = 0
                    await RisingEdge(d.other_clk)
                    return v

    async def write(self, at, *values):
        for v in values:
            await self.cycle(at, 1, v)

    async def read(self, at):
        return await self.cycle(at, 0)

    async def bytes(self, at):
        """all bytes which lie in a buffer"""
        n = await self.read(at + 2) << 8 | await self.read(at + 3)
        return [await self.read(at) for _ in range(n)]
