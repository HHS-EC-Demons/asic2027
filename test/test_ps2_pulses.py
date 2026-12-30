# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import ps2
from board import Board
from chip import fresh
from spikes import Spikes


@cocotb.test()
@cocotb.parametrize(seed=list(range(16)))
async def keyboard_beside_pulses(dut, seed):
    """a short pulse is no request, and bits come from a host which moves data early or late"""
    c = await fresh(dut)
    Spikes(c, (2, 3), seed)
    b = Board(c)
    h = ps2.Host(b)
    cocotb.start_soon(b.run())
    await c.run("ps2_device")
    await Timer(200, "us")
    for byte, late in (0xED, 0), (0x22, 4.4), (0xA5, 0.2), (0x5B, 20):
        assert await h.send(byte, late=late)
        assert await c.drain(1, 1) == [byte]
        await Timer(60, "us")
    for byte in 0x1C, 0xE0:
        await c.push(0, [byte])
        assert await h.receive() == byte
