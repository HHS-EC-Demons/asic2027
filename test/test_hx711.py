# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import RisingEdge, Timer

from chip import fresh


async def scale(c, readings, highs):
    """an HX711, which moves its data 100 ns after each rise of its clock"""
    for value in readings:
        await Timer(20, "us")
        c.set_ui(0, 0)
        for i in range(25):
            while not c.uo(0):
                await RisingEdge(c.dut.clk)
            up = 0
            await Timer(100, "ns")
            c.set_ui(0, value >> 23 - i & 1 if i < 24 else 1)
            while c.uo(0):
                await RisingEdge(c.dut.clk)
                up += 1
            highs.append(up)


@cocotb.test()
async def weights(dut):
    c = await fresh(dut)
    await c.run("hx711")
    r = random.Random(1)
    readings, highs = [0, 0xFFFFFF, 0x800000, 1] + [r.randrange(1 << 24) for _ in range(4)], []
    cocotb.start_soon(scale(c, readings, highs))
    for value in readings:
        high, low = await c.drain(1, 2)
        assert high << 8 | low == value
    assert max(highs) < 3000, "a clock stayed high for 50 us"
