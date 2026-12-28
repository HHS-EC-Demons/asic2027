# SPDX-License-Identifier: Apache-2.0
"""silent devices on 8 wires in random order, found by driving wires and listening on all others at once"""

import random

import cocotb
from cocotb.triggers import First, Timer

import jtag
import swd
from board import Board
from chip import fresh

DEBUG = 1
JTAG_ID, SWD_ID = 0x4BA00477, 0x0BC11477


class Tap(jtag.Tap):
    """a tap which bears wrong wires, since tms may move with tck while somebody searches"""

    async def run(self):
        b = self.b
        while True:
            before = b.level[jtag.TMS], b.level[self.tdi]
            await First(b.moved[jtag.TCK].wait(), b.moved[jtag.TMS].wait(), b.moved[self.tdi].wait())
            if b.level[jtag.TCK] == self.clock:
                continue
            self.clock ^= 1
            if self.clock:
                self.step(*before)
            else:
                await Timer(15, "ns")
                on = self.state in ("shdr", "shir")
                b.drive(self.tdo, self.sh & 1 if on else None, "tap")

    clock = 1


class Port(swd.Target):
    """an swd port which bears wrong wires"""

    async def heard(self):
        return await self.rise()


async def setup(dut):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    return c, b


async def search(c, part, leave=0, **defs):
    await c.run("probe", **defs)
    await c.push(0, [part | leave << 8])


async def found(c, tries=20000):
    """kind, wires and id of a next device, or None at an end"""
    kind = (await c.drain(1, 1, tries))[0]
    if not kind:
        return None
    wires, low, high = await c.drain(1, 3)
    return kind, wires, high << 16 | low


def order(seed, n):
    return random.Random(seed).sample(range(8), n)


@cocotb.test()
@cocotb.parametrize(seed=[1, 2])
async def jtag_port(dut, seed):
    c, b = await setup(dut)
    tck, tms, tdo, tdi = order(seed, 4)
    jtag.TCK, jtag.TMS = tck, tms
    tap = Tap(b, 4, JTAG_ID, tdi=tdi, tdo=tdo)
    cocotb.start_soon(tap.run())
    await search(c, DEBUG)
    assert await found(c) == (1, tck | tms << 4 | tdo << 8 | tdi << 12, JTAG_ID)
    assert await found(c) is None
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(seed=[3, 4])
async def swd_port(dut, seed):
    c, b = await setup(dut)
    clk, dio = order(seed, 2)
    swd.CLK, swd.DIO = clk, dio
    cocotb.start_soon(Port(b).run())
    await search(c, DEBUG)
    assert await found(c) == (2, clk | dio << 4, SWD_ID)
    assert await found(c) is None
    assert (await c.status())["late"] == 0


@cocotb.test()
async def nobody(dut):
    """a wire tied low and another which chatters, and no device"""
    c, b = await setup(dut)
    b.drive(2, 0)

    async def chatter():
        r = random.Random(1)
        while True:
            b.drive(6, r.getrandbits(1))
            await Timer(r.randrange(200, 20000), "ns")
    cocotb.start_soon(chatter())
    await search(c, DEBUG)
    assert await found(c) is None
