# SPDX-FileCopyrightText: 2026 HHS-EC-Demons
# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

BIT = 521  # clocks per bit, 115200 baud at 60 MHz


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 16666, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


def pin(dut, n):
    return (int(dut.uo_out.value) >> n) & 1


async def read_byte(dut):
    """Receiver written apart from the design, samples the middle of each bit."""
    while pin(dut, 0):
        await FallingEdge(dut.clk)
    await ClockCycles(dut.clk, BIT // 2)
    assert pin(dut, 0) == 0, "start bit"
    value = 0
    for i in range(8):
        await ClockCycles(dut.clk, BIT)
        value |= pin(dut, 0) << i
    await ClockCycles(dut.clk, BIT)
    assert pin(dut, 0) == 1, "stop bit"
    return value


async def send(dut, value):
    dut.ui_in.value = value
    dut.uio_in.value = 1
    await ClockCycles(dut.clk, 4)
    dut.uio_in.value = 0


@cocotb.test()
async def idle_after_reset(dut):
    await reset(dut)
    for _ in range(50):
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == 1
        assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def sends_bytes(dut):
    await reset(dut)
    rng = random.Random(1)
    for value in [0x00, 0xFF, 0x55, 0x41] + [rng.randrange(256) for _ in range(6)]:
        reader = cocotb.start_soon(read_byte(dut))
        await send(dut, value)
        got = await reader
        assert got == value, f"sent {value:02x}, got {got:02x}"
        while pin(dut, 1):
            await FallingEdge(dut.clk)


@cocotb.test()
async def reset_stops_a_byte(dut):
    await reset(dut)
    await send(dut, 0x00)
    await ClockCycles(dut.clk, 3 * BIT)
    assert pin(dut, 1) == 1
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    assert int(dut.uo_out.value) == 1
