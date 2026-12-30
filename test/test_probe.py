# SPDX-License-Identifier: Apache-2.0
"""silent devices on 8 wires in random order, found by driving wires and listening on all others at once"""

import random

import cocotb
from cocotb.triggers import First, Timer

import i2c_bus
import jtag
import swd
from board import Board, now
from chip import CLK_PS, fresh

DEBUG, FLASH, I2C = 1, 2, 3
JTAG_ID, SWD_ID = 0x4BA00477, 0x0BC11477
CHAIN = [0x23727093, None, 0x06413041, JTAG_ID]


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


class Flash:
    """answers a read of its id, mode 0 or 3, and nothing else"""

    def __init__(self, board, clk, cs, mosi, miso, ident):
        self.b, self.clk, self.cs, self.mosi, self.miso, self.ident = board, clk, cs, mosi, miso, ident

    async def run(self):
        b = self.b
        while True:
            await b.fall(self.cs)
            got, n = 0, 0
            while not b.level[self.cs]:
                await First(b.moved[self.clk].wait(), b.moved[self.cs].wait())
                if b.level[self.cs]:
                    break
                if b.level[self.clk]:
                    if n < 8:
                        got = got << 1 | b.level[self.mosi]
                    n += 1
                elif n >= 8:
                    await Timer(7, "ns")
                    k = n - 8
                    b.drive(self.miso, self.ident >> 23 - k & 1 if got == 0x9F and k < 24 else None, "flash")
            b.drive(self.miso, None, "flash")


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
    tap, lasts = Tap(b, 4, JTAG_ID, tdi=tdi, tdo=tdo), []
    cocotb.start_soon(tap.run())
    cocotb.start_soon(b.phases(tck, lasts))
    await search(c, DEBUG)
    assert await found(c) == (1, tck | tms << 4 | tdo << 8 | tdi << 12, JTAG_ID)
    assert await found(c) is None
    assert min(lasts) >= 30 * CLK_PS, "tck moves too soon"
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(chips=[2, 4])
async def jtag_chain(dut, chips):
    """chips in a row from tdi to tdo, as in many microcontrollers, and one of four has no id"""
    c, b = await setup(dut)
    ids = CHAIN[-chips:]
    tck, tms, tdo, tdi = order(chips, 4)
    jtag.TCK, jtag.TMS = tck, tms
    wires = [tdi, 29, 30, 31][:chips] + [tdo]
    for ident, a, z in zip(ids, wires, wires[1:]):
        cocotb.start_soon(Tap(b, 4, ident, tdi=a, tdo=z).run())
    await search(c, DEBUG)
    for ident in reversed(ids):
        assert await found(c) == (1, tck | tms << 4 | tdo << 8 | tdi << 12, ident or 0)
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
@cocotb.parametrize(seed=[5, 6])
async def spi_flash(dut, seed):
    c, b = await setup(dut)
    clk, cs, mosi, miso = order(seed, 4)
    cocotb.start_soon(Flash(b, clk, cs, mosi, miso, 0xEF4018).run())
    await search(c, FLASH)
    assert await found(c) == (3, clk | cs << 4 | mosi << 8 | miso << 12, 0xEF4018)
    assert await found(c) is None
    assert (await c.status())["late"] == 0


@cocotb.test()
async def i2c_devices(dut):
    """two devices on one bus, with two of 8 wires left alone and 1 MHz to keep this short"""
    c, b = await setup(dut)
    scl, sda, *_, u, v = order(7, 8)
    i2c_bus.SCL, i2c_bus.SDA = scl, sda
    for addr in (0x50, 0x3C):
        cocotb.start_soon(i2c_bus.Memory(b, addr).run())
    leave = sum(1 << w for w in range(8) if w not in (scl, sda, u, v))
    await search(c, I2C, leave, STEP=20)
    assert await found(c) == (4, scl | sda << 4, 0x3C)
    assert await found(c) == (4, scl | sda << 4, 0x50)
    assert await found(c) is None
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(part=[DEBUG, FLASH, I2C])
async def nobody(dut, part):
    """a wire tied low and another which chatters, and no device"""
    c, b = await setup(dut)
    b.drive(2, 0)

    async def chatter():
        r = random.Random(part)
        while True:
            b.drive(6, r.getrandbits(1))
            await Timer(r.randrange(200, 20000), "ns")
    cocotb.start_soon(chatter())
    await search(c, part, 0xB0 if part == I2C else 0, STEP=20)
    assert await found(c) is None


@cocotb.test()
@cocotb.parametrize(seed=[1, 2])
async def whole_board(dut, seed):
    """8 test points of a board with a debug port, a flash and a sensor, and wires with a name are left alone"""
    c, b = await setup(dut)
    w = order(seed, 8)
    swd.CLK, swd.DIO, i2c_bus.SCL, i2c_bus.SDA = w[:4]
    cocotb.start_soon(Port(b).run())
    cocotb.start_soon(i2c_bus.Memory(b, 0x68).run())
    cocotb.start_soon(Flash(b, *w[4:], 0xC22018).run())
    t = now()
    await search(c, DEBUG)
    assert await found(c) == (2, w[0] | w[1] << 4, SWD_ID)
    assert await found(c) is None
    known = 1 << w[0] | 1 << w[1]
    await c.push(0, [FLASH | known << 8])
    assert await found(c) == (3, w[4] | w[5] << 4 | w[6] << 8 | w[7] << 12, 0xC22018)
    assert await found(c) is None
    known = 0xFF ^ 1 << w[2] ^ 1 << w[3]
    await c.push(0, [I2C | known << 8])
    assert await found(c) == (4, w[2] | w[3] << 4, 0x68)
    assert await found(c) is None
    cocotb.log.info(f"three devices on 8 wires after {(now() - t) / 1e9:.1f} ms")
    assert (await c.status())["late"] == 0
