# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import can
from can import Frame
from test_can import EXT, STD, begin, heard, result, words

ASK = Frame(0x155, [0x33, 0xF0])
RATES = [1000, 800, 500, 250, 125, 100, 83.333, 50]


async def break_off(node):
    """a glitch, then a frame with one wrong bit"""
    bits = can.stuff(STD[0].bits())
    await can.play(node, [1] * 12 + [0, 1, 1] + bits[:30] + [1 - bits[30]] + bits[31:])


async def joined(c, kbit, node):
    """chip has found a rate, so it can send"""
    assert await c.read(10) == [round(60000 / kbit)]
    node.errors.clear()
    await c.push(0, words(EXT[3]))
    assert await result(c) == 0
    await Timer(round(5e9 / kbit), "ps")
    assert node.got == [EXT[3]] and node.errors == []
    assert (await c.status())["late"] == 0


async def find(dut, kbit, noise):
    c, bus = await begin(dut, 0)
    node = can.Node(bus, kbit * 1000, 0.01 * noise)
    if noise:
        await break_off(node)
        assert await c.pull(1) == [None]
        await Timer(1, "ms")
    cocotb.start_soon(node.run())
    node.send(ASK)
    node.send(EXT[0])
    await heard(c, [ASK, EXT[0]])
    # a first good frame gets its ack too
    assert node.errors == []
    await joined(c, kbit, node)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=RATES)
async def finds_rate(dut, kbit):
    await find(dut, kbit, 0)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 125])
async def finds_rate_on_a_busy_bus(dut, kbit):
    """noise, then a sender that repeats one frame without a pause until an ack"""
    c, bus = await begin(dut, 0)
    node = can.Node(bus, kbit * 1000, -0.01)
    await break_off(node)
    cocotb.start_soon(node.run())
    node.send(ASK)
    await heard(c, [ASK], 3000)
    assert set(node.errors) == {"ack"}
    await joined(c, kbit, node)
