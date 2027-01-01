# SPDX-License-Identifier: Apache-2.0
"""a uart which talks without a pause, where two neighbour bits which never change also fit upside down"""

import itertools
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import uart
from chip import fresh, program
from test_nine import NAMES, RATES, run_of

TEXT = b"temperature 21.5 C, pressure 1013 hPa, humidity 44 percent, door closed, battery 3.71 V\r\n"
BOARD = [73, 123, 103, 185, 151, 177, 230, 220, 13, 229, 184, 131, 123, 31, 38, 36, 108, 73, 127, 145,
         185, 84, 22, 239, 88, 200, 71, 92, 62, 154, 149, 66, 249, 126, 51, 220, 190, 14, 6, 130]


def fixed(r, at):
    """a byte whose bits at and at + 1 are 0 and 1, where a start bit is -1 and a stop bit is 8"""
    v = r.randrange(256)
    return v & ~(1 << at) & 255 | 1 << at + 1 & 255 if at >= 0 else v | 1


async def listen(dut, letters, flip, late, pause, baud=1000000):
    """letters gives bytes, and pause is how many come without a rest"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    wire, said = 1 + flip, []
    c.set_uio(wire, 1 ^ flip)

    async def talk():
        while True:
            for _ in range(pause or 100):
                said.append(next(letters))
                await uart.send(lambda v: c.set_uio(wire, v ^ flip), said[-1:], baud)
            if pause:
                await Timer(50, "us")

    if late:
        cocotb.start_soon(talk())
        await Timer(1234, "us")
    await c.go(0)
    if not late:
        await Timer(200, "us")
        cocotb.start_soon(talk())
    n, wires = await c.drain(1, 2, tries=12000)
    dut._log.info(f"{NAMES[n]} after {len(said)} bytes, wires {wires:04x}")
    assert (NAMES[n], wires >> 5 & 31, RATES[wires & 31]) == ("uart", 20 + wire, baud)
    assert wires >> 15 == flip, "all levels are turned around"
    told = await c.drain(1, 14)
    assert run_of(told, said, 8), f"told {told}, sent {said}"


@cocotb.test()
@cocotb.parametrize(flip=[0, 1], late=[False, True])
async def text(dut, flip, late):
    """gets a name while its sender never pauses"""
    await listen(dut, itertools.cycle(TEXT), flip, late, 0)


@cocotb.test()
@cocotb.parametrize(at=[-1, 3, 7], flip=[0, 1], late=[False, True])
async def two_bits(dut, at, flip, late):
    """no wrong name comes in 300 bytes without a pause, then a right one"""
    r = random.Random(f"{at}{flip}{late}")
    pause = 100 if late and at < 7 else 300         # in mid traffic only a rest tells its level, unless this is text
    await listen(dut, (fixed(r, at) for _ in itertools.count()), flip, late, pause)


@cocotb.test()
@cocotb.parametrize(baud=[115200, 1000000])
async def all_bytes_after_a_rest(dut, baud):
    """a name comes in mid traffic, and a rest of 24 bits then tells where a byte begins"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    r, said, rests = random.Random(baud), [], []

    async def talk():
        while True:
            for _ in range(14):
                said.append(r.randrange(256))
                await uart.send(lambda v: c.set_uio(2, v), said[-1:], baud)
            rests.append((get_sim_time("us"), len(said)))
            await Timer(24000000 // baud, "us")

    cocotb.start_soon(talk())
    await Timer(1234, "us")
    await c.go(0)
    n, wires = await c.drain(1, 2, tries=20000)
    named = get_sim_time("us")
    assert (NAMES[n], wires >> 5 & 31, RATES[wires & 31]) == ("uart", 22, baud)
    told = []
    while len([1 for at, _ in rests if at > named]) < 4:
        told += await c.drain(1, 1, tries=20000)
    first = next(i for at, i in rests if at > named)
    dut._log.info(f"{len(told)} words told, {len(said) - first} bytes sent after a rest")
    want = said[first:first + 28]
    assert any(told[i:i + 28] == want for i in range(len(told))), f"told {told}, sent {want}"


@cocotb.test()
async def random_bytes(dut):
    """40 bytes a computer sent to a real board, whose first 26 came out upside down"""
    await listen(dut, itertools.cycle(BOARD), 0, False, 40, 230400)
