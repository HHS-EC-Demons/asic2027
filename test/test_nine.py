# SPDX-License-Identifier: Apache-2.0
"""an unknown device on uio0 to uio3 in any wire order, chip names its protocol and tells its traffic"""

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import can
import eth
import i2c
import jtag
import ps2
import swd
import uart
import usb
from board import Board
from chip import fresh, program
from test_identify import spi_frame

NAMES = [None, "uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
RATES = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600,
         500000, 250000, 125000, 100000, 83333]
FIRST = 0x8000                  # marks a first word of each message


class Pins:
    """wires 0 to 3 of a board reach uio0 to uio3 in another order"""

    def __init__(self, chip, order):
        self.dut, self.chip, self.order = chip.dut, chip, order

    def set_uio(self, wire, v):
        if wire < 4:
            self.chip.set_uio(self.order[wire], v)


def board(c, order):
    b = Board(Pins(c, order))
    cocotb.start_soon(b.run())
    return b


# each device talks for as long as its caller wants, and lists what it said
async def uart_talks(c, r, w, said):
    baud, flip = r.choice(RATES[:9]), r.randrange(2)
    c.set_uio(w[0], 1 ^ flip)
    yield "uart", None, w[0], RATES.index(baud), flip
    while True:
        text = [r.randrange(256) for _ in range(r.randrange(4, 12))]
        said += text
        await uart.send(lambda v: c.set_uio(w[0], v ^ flip), text, baud)
        await Timer(r.randrange(1, 300), "us")
        yield


async def spi_talks(c, r, w, said):
    cs, sck, mosi, miso = w
    mode, half = r.randrange(4), r.choice([100, 250, 500, 1000])
    c.set_uio(sck, mode >> 1)
    yield "spi", sck, (mosi, miso), cs + 20, int(mode in (1, 2))
    while True:
        frame = [(r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 5))]
        said.append(frame)
        await spi_frame(c, cs, sck, mosi, miso, mode, frame, half)
        await Timer(r.randrange(1, 200), "us")
        yield


async def i2c_talks(c, r, w, said):
    bus = i2c.Bus(c, w[0], w[1])
    mem = i2c.Memory(bus, 0x50)
    ctrl = i2c.Controller(bus, r.choice([50, 100, 400]))
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    yield "i2c", None, w[1], w[0] + 20, 0
    while True:
        at, v = r.randrange(256), r.randrange(256)
        await ctrl.start()
        for b in (0xA0, at, v):
            assert await ctrl.write(b)
        await ctrl.stop()
        await Timer(r.randrange(5, 200), "us")
        await ctrl.start()
        for b in (0xA0, at):
            assert await ctrl.write(b)
        await ctrl.start()
        assert await ctrl.write(0xA1)
        assert await ctrl.read(True) == v
        end = await ctrl.read(False)
        await ctrl.stop()
        said += [FIRST | 0xA0 << 1, at << 1, v << 1, FIRST | 0xA0 << 1, at << 1,
                 FIRST | 0xA1 << 1, v << 1, end << 1 | 1]
        await Timer(r.randrange(5, 200), "us")
        yield
