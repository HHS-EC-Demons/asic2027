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
LONG = 0x4000                   # and an id of 29 bits here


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
    wide = r.random() < 0.5
    a, b = can.Node(bus, RATES[rate], 0.001), can.Node(bus, RATES[rate], -0.001)
    bus.attach(lambda v: c.set_uio(w[0], v))
    cocotb.start_soon(a.run())
    cocotb.start_soon(b.run())
    yield "can", None, w[0], rate, 0
    while True:
        data = [r.randrange(256) for _ in range(r.randrange(9))]
        frame = can.Frame(r.randrange(1 << 29 if wide else 1 << 11), data, ext=wide)
        r.choice([a, b]).send(frame)
        n = len(a.sent) + len(b.sent)
        while len(a.sent) + len(b.sent) == n:
            await Timer(5, "us")
        said += [FIRST | (LONG | frame.ident >> 18 if wide else frame.ident), *data]    # first 11 bits of an id
        await Timer(r.randrange(1, 300), "us")
        yield


TALKS = dict(uart=uart_talks, spi=spi_talks, i2c=i2c_talks, usb=usb_talks, ethernet=ethernet_talks,
             jtag=jtag_talks, swd=swd_talks, ps2=ps2_talks, can=can_talks)
SPARE = dict(uart=[1, 2, 3], spi=[], i2c=[2, 3], usb=[2, 3], ethernet=[1, 2, 3], jtag=[], swd=[0, 1], ps2=[0, 1], can=[1, 2, 3])


async def go_on(dev):
    async for _ in dev:
        pass


async def noise(c, r, wire):
    """a spare wire which holds one level, or changes now and then"""
    step = r.choice([0, 0, 30000, 200000])
    c.set_uio(wire, r.randrange(2))
    while step:
        await Timer(r.randrange(step // 3, step * 2), "ns")
        c.set_uio(wire, 1 ^ c.uio >> wire & 1)


def run_of(told, said, wrong=0):
    """how many words were told wrong at first, and where all others begin in said"""
    for skip in range(wrong + 1):
        part = told[skip:]
        for i in range(len(said) - len(part) + 1):
            if said[i:i + len(part)] == part:
                return skip, i
    return None


async def meet(dut, kind, seed, late=False, busy=False):
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    r = random.Random(f"{kind}{seed}")
    w, said, changes = r.sample(range(4), 4), [], []
    put = c.set_uio

    def count(wire, v):
        if c.uio >> wire & 1 != v:
            changes.append(get_sim_time("us"))
        put(wire, v)

    c.set_uio = count
    dev = TALKS[kind](c, r, w, said)
    want = await anext(dev)
    if busy:
        for i in SPARE[kind]:
            cocotb.start_soon(noise(c, r, w[i]))
    if late:
        cocotb.start_soon(go_on(dev))
        await Timer(r.randrange(900, 5000), "us")
        changes.clear()
    await c.go(0)
    began = get_sim_time("us")
    if not late:
        await Timer(r.randrange(150, 500), "us")
        cocotb.start_soon(go_on(dev))
    n, wires = await c.drain(1, 2, tries=20000)
    took, seen = get_sim_time("us") - began, len(changes)
    clk, data, last, turned = (wires >> 10 & 31) - 20, (wires >> 5 & 31) - 20, wires & 31, wires >> 15
    name, w_clk, w_data, w_last, w_turned = want
    dut._log.info(f"{NAMES[n]} after {took / 1000:.2f} ms and {seen} changes, wires {clk} {data} {last} {turned}")
    assert NAMES[n] == name, f"named {NAMES[n]}, is {name}"
    assert w_clk is None or clk == w_clk
    assert data in w_data if isinstance(w_data, tuple) else data == w_data
    assert w_last is None or last == w_last
    assert turned == w_turned

    told = await c.drain(1, 14, tries=20000)
    for _ in range(100):        # a device lists a message once all of it is out
        flat = said
        if name == "spi":       # this program hears one data wire
            side = w_data.index(data)
            flat = [p[side] | FIRST * (i == 0) for f in said for i, p in enumerate(f)]
        # a uart met in mid message may read a few bytes wrong until its line rests
        at = run_of(told, flat, 8 if late and name == "uart" else 0)
        if at:
            break
        await Timer(100, "us")
    dut._log.info(f"tells traffic, words wrong and first word {at}")
    assert at, f"told {told}, sent {flat[:40]}"
    if not late and seen < 500:
        assert at == (0, 0), "a first message is missing"


@cocotb.test()
@cocotb.parametrize(kind=list(TALKS), seed=[1, 2])
async def from_rest(dut, kind, seed):
    await meet(dut, kind, seed)


@cocotb.test()
async def frames_in_a_row(dut):
    """ethernet frames with the shortest legal rest of 9.6 us between, each one is told"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    c.set_uio(2, 0)
    await c.go(0)
    line = eth.Talker(lambda v: c.set_uio(2, v), error=1e-4, jitter=3000)
    r = random.Random(1)
    frames = [[r.randrange(256) for _ in range(r.randrange(20, 90))] for _ in range(8)]

    async def talk():
        await Timer(150, "us")
        for f in frames:
            await line.send(eth.packet(f))
            await Timer(9300, "ns")     # last 300 ns of a frame belong to this rest
    cocotb.start_soon(talk())
    n, wires = await c.drain(1, 2)
    assert (NAMES[n], wires >> 5 & 31) == ("ethernet", 22)
    told = await c.drain(1, 7 * len(frames))
    assert told == [a | b << 8 for f in frames for a, b in zip(f[:14:2], f[1:14:2])]


@cocotb.test()
async def stops_in_a_last_clock(dut):
    """an i2c controller which ends its reads while scl is still high, as some real ones do"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    bus = i2c.Bus(c, 3, 0)
    mem = i2c.Memory(bus, 0x50)
    ctrl = i2c.Controller(bus, 100)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    await c.go(0)
    said = []

    async def talk():
        for at in range(0, 160, 16):
            await Timer(40, "us")
            await ctrl.start()
            assert await ctrl.write(0xA0) and await ctrl.write(at)
            await ctrl.start()
            assert await ctrl.write(0xA1)
            said.extend([FIRST | 0xA0 << 1, at << 1, FIRST | 0xA1 << 1])
            said.append(await ctrl.read(True) << 1)
            v = 0
            for _ in range(8):
                v = v << 1 | await ctrl.clock(1)
            said.append(v << 1)
            bus.drive("ctrl", sda=0)
            await ctrl.tick()
            bus.drive("ctrl", scl=1)
            await ctrl.tick()
            bus.drive("ctrl", sda=1)
            await ctrl.tick(6)
    cocotb.start_soon(talk())
    n, wires = await c.drain(1, 2)
    assert (NAMES[n], wires >> 10 & 31, wires >> 5 & 31) == ("i2c", 23, 20)
    assert await c.drain(1, 40, 4000) == said[:40]


@cocotb.test()
@cocotb.parametrize(addr=[0x20, 0x40])
async def reads_of_a_sensor(dut, addr):
    """register 0 of a sensor beside two low wires, where each read ends without an answer

    its address has a single 1, so a guess with both wires swapped lives longer than a first message
    """
    c = await fresh(dut)
    for wire in (0, 2):
        c.set_uio(wire, 0)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    bus = i2c.Bus(c, 1, 3)
    mem = i2c.Memory(bus, addr)
    ctrl = i2c.Controller(bus, 100)
    cocotb.start_soon(bus.run())
    cocotb.start_soon(mem.run())
    await c.go(0)
    await Timer(40, "us")
    said = [FIRST | addr << 2, 0]

    async def talk():
        await ctrl.start()
        assert await ctrl.write(addr << 1) and await ctrl.write(0)
        await ctrl.stop()
        for _ in range(9):
            await ctrl.start()
            assert await ctrl.write(addr << 1 | 1)
            said.extend([FIRST | addr << 2 | 2, await ctrl.read(True) << 1, await ctrl.read(False) << 1 | 1])
            await ctrl.stop()
            await Timer(20, "us")
    talking = cocotb.start_soon(talk())
    n, wires = await c.drain(1, 2)
    assert (NAMES[n], wires >> 10 & 31, wires >> 5 & 31) == ("i2c", 21, 23)
    told = await c.drain(1, 20, 4000)
    await talking
    assert told == said[:20], f"told {told}, sent {said[:20]}"


@cocotb.test()
async def two_packets(dut):
    """a keyboard without news, called once soon after our chip begins to listen, and then a silent line"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    line = usb.Cable(c, dp=3, dm=0)
    cocotb.start_soon(line.run())
    await c.go(0)
    await Timer(40, "us")
    packets = [usb.token(usb.IN, 5, 1), [usb.pid(usb.NAK)]]
    for p in packets:
        await line.say(p)
        await Timer(3 * line.bit, "ps")
    n, wires = await c.drain(1, 2)
    assert (NAMES[n], wires >> 10 & 31, wires >> 5 & 31) == ("usb", 20, 23)
    assert await c.drain(1, 4) == [w for p in packets for w in (FIRST | p[0], *p[1:])]


@cocotb.test()
@cocotb.parametrize(order=[(0, 1, 2, 3), (0, 2, 1, 3)])
async def first_ids(dut, order):
    """a debug session at 4 mhz without a rest, whose ids are told from a first one on for either order of its data wires"""
    c = await fresh(dut)
    await c.load(program("nine"))
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    b = board(c, order)
    dev, ctrl = jtag.Tap(b, 4, 0), jtag.Controller(b, 4)
    ids = [0x0BA00477 + (i << 12) for i in range(60)]

    async def talk():
        await Timer(150, "us")
        for dev.idcode in ids:
            await ctrl.reset()
            assert await ctrl.dr(0, 32) == dev.idcode
    cocotb.start_soon(dev.run())
    await c.go(0)
    cocotb.start_soon(talk())
    n, wires = await c.drain(1, 2)
    assert (NAMES[n], wires) == ("jtag", 23 << 10 | 20 << 5 | order[jtag.TDO] + 20)
    assert await c.drain(1, 16) == [w for v in ids[:8] for w in (v & 0xFFFF, v >> 16)]
