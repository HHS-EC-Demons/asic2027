# SPDX-License-Identifier: Apache-2.0
"""a uart which talks without a pause, where two neighbour bits which never change also fit upside down"""

import itertools
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import uart
from chip import GATES, fresh, program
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


@cocotb.test(skip=GATES)
async def slow_bytes_after_a_rest(dut):
    """a slow byte is heard live, and a rest tells where a next one begins, so no byte after this rest is lost, and 5 bytes are too few to find a place without"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    r, texts, told = random.Random(1), [], []

    async def talk():
        while True:
            texts.append((get_sim_time("us"), r.randbytes(5)))
            await uart.send(lambda v: c.set_uio(2, v), texts[-1][1], 4800)
            await Timer(8, "ms")

    async def hear():
        while True:
            v = (await c.pull(1, 1))[0]
            if v is not None:
                return v
            await Timer(200, "us")

    await c.go(0)
    await Timer(200, "us")
    cocotb.start_soon(talk())
    n, wires = await hear(), await hear()
    named = get_sim_time("us") + 3000
    assert (NAMES[n], wires >> 5 & 31, wires & 31) == ("uart", 22, 17)      # a place in RATES of nine.s, 4,800 baud
    while not (want := [text for at, text in texts[:-1] if at > named]):
        told.append(await hear())
    dut._log.info(f"a name in text {len(texts) - 2}, then {len(told)} words")
    assert told[-6:-1] == list(want[0]), f"told {told}, sent {list(want[0])}"


@cocotb.test()
async def random_bytes(dut):
    """40 bytes a computer sent to a real board, whose first 26 came out upside down"""
    await listen(dut, itertools.cycle(BOARD), 0, False, 40, 230400)
