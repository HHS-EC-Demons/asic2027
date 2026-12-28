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


async def usb_talks(c, r, w, said):
    line = usb.Cable(c, dp=w[0], dm=w[1], error=r.uniform(-0.01, 0.01))
    cocotb.start_soon(line.run())
    yield "usb", w[1], w[0], None, 0
    while True:
        await line.strobe()
        await Timer(r.randrange(3, 60), "us")
        body = [r.randrange(256) for _ in range(r.randrange(1, 9))]
        for p in (usb.token(usb.IN, 5, 1), usb.data(usb.DATA0, body), [usb.pid(usb.ACK)]):
            said += [FIRST | p[0], *p[1:]]
            await line.say(p)
            await Timer(3 * line.bit, "ps")
        await Timer(r.randrange(100, 900), "us")
        yield


async def ethernet_talks(c, r, w, said):
    c.set_uio(w[0], 0)
    t = eth.Talker(lambda v: c.set_uio(w[0], v), error=r.uniform(-1e-4, 1e-4), jitter=3000, seed=r.random())
    yield "ethernet", None, w[0], None, 0
    while True:
        await t.pulse()
        await Timer(r.randrange(20, 200), "us")
        body = [r.randrange(256) for _ in range(r.randrange(20, 90))]
        said += [a | b << 8 for a, b in zip(body[:14:2], body[1:14:2])]
        await t.send(eth.packet(body))
        await Timer(r.randrange(20, 200), "us")
        yield


async def jtag_talks(c, r, w, said):
    b = board(c, w)
    part = r.getrandbits(32) & ~0xFFF | r.choice([0x477, 0x093, 0x041, 0x0DD])
    dev = jtag.Tap(b, 4, part)
    ctrl = jtag.Controller(b, r.choice([0.25, 1, 4]))
    cocotb.start_soon(dev.run())
    yield "jtag", w[jtag.TCK], w[jtag.TMS], w[jtag.TDO] + 20, 0
    while True:
        await ctrl.reset()
        assert await ctrl.dr(0, 32) == part
        said += [part & 0xFFFF, part >> 16]
        await Timer(r.randrange(1, 300), "us")
        yield


async def swd_talks(c, r, w, said):
    b = board(c, w)
    dev = swd.Target(b)
    probe = swd.Probe(b, r.choice([0.25, 1, 4]))
    cocotb.start_soon(dev.run())
    yield "swd", w[swd.CLK], w[swd.DIO], None, 0
    first = True
    while True:
        if first:
            await probe.switch()
            assert await probe.get(0, 0) == (swd.OK, dev.idcode)
            said += [FIRST | 0x25, dev.idcode & 0xFFFF, dev.idcode >> 16]
            first = False
        v = r.getrandbits(32) & ~0xFF
        assert await probe.put(0, 8, v) == swd.OK
        said += [FIRST | 0x0D, v & 0xFFFF, v >> 16]
        await probe.send(0, 8)
        await Timer(r.randrange(1, 300), "us")
        yield


async def ps2_talks(c, r, w, said):
    b = board(c, w)
    dev = ps2.Device(b, r.choice([32, 38, 45]))
    yield "ps2", w[ps2.CLK], w[ps2.DATA], None, 0
    while True:
        key = r.randrange(256)
        assert await dev.send(key)
        said.append(key)
        await Timer(r.randrange(60, 1000), "us")
        yield


async def can_talks(c, r, w, said):
    bus = can.Bus()
    rate = r.choice([0, 9, 10, 11, 12, 13])
    a, b = can.Node(bus, RATES[rate], 0.001), can.Node(bus, RATES[rate], -0.001)
    bus.attach(lambda v: c.set_uio(w[0], v))
    cocotb.start_soon(a.run())
    cocotb.start_soon(b.run())
    yield "can", None, w[0], rate, 0
    while True:
        frame = can.Frame(r.randrange(2048), [r.randrange(256) for _ in range(r.randrange(9))])
        r.choice([a, b]).send(frame)
        n = len(a.sent) + len(b.sent)
        while len(a.sent) + len(b.sent) == n:
            await Timer(5, "us")
        said += [FIRST | frame.ident, *frame.data]
        await Timer(r.randrange(1, 300), "us")
        yield
