# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import uart
from chip import CLK_PS, fresh, program
from line import Line

PAR = {"none": 1, "space": 4, "mark": 5, "even": 6, "odd": 7}
FRAMING, PARITY, BREAK = 0x8000, 0x4000, 0xA000


def clocks(baud):
    return round(1e12 / baud / CLK_PS)


def sample(bits, n, seed=1):
    top = (1 << bits) - 1
    r = random.Random(seed)
    return ([0, top, 0x155 & top, 0xAA & top] + [r.randint(0, top) for _ in range(n)])[:n]


async def talker(dut, baud, bits=8, parity="none", stop=1, first=()):
    c = await fresh(dut)
    await c.load(program("uart_any_tx", BIT=clocks(baud), BITS=bits, PAR=PAR[parity], STOP=stop))
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    await c.push(0, first)          # queue holds words before start, so frames touch
    await c.go(0)
    return c, line


async def listener(dut, baud, bits=8, parity="none"):
    c = await fresh(dut)
    await c.run("uart_any_rx", BIT=clocks(baud), BITS=bits, PAR=PAR[parity])
    return c


async def check_sent(c, line, data, baud, bits, parity, stop):
    n = 1 + bits + (parity != "none") + stop
    await Timer(round((len(data) * n + 2) * 1e12 / baud), "ps")
    got = uart.decode(line, baud, bits, parity, stop)
    assert [f["data"] for f in got] == data
    assert all(f["parity"] and f["stop"] for f in got)
    slack = CLK_PS * baud / 1e12
    assert max(f["error"] for f in got) < 0.02 + slack
    assert all(abs(f["spare"]) < 0.02 + slack for f in got[:-1]), "frames must touch"
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(bits=[5, 6, 7, 8, 9], parity=list(PAR), stop=[1, 2])
async def tx_format(dut, bits, parity, stop):
    data = sample(bits, 6)
    c, line = await talker(dut, 3e6, bits, parity, stop, data)
    await check_sent(c, line, data, 3e6, bits, parity, stop)


@cocotb.test()
@cocotb.parametrize(baud=[9600, 115200, 921600, 6000000, 10000000, 12000000, 15000000])
async def tx_rate(dut, baud):
    data = sample(8, 2 if baud < 1e5 else 14)
    c, line = await talker(dut, baud, first=data)
    await check_sent(c, line, data, baud, 8, "none", 1)


@cocotb.test()
async def tx_word_at_any_time(dut):
    """a word may arrive on any clock near an end of a frame"""
    c, line = await talker(dut, 2.4e6)
    want = []
    for gap in range(120):
        await c.push(0, [0x55])
        await c.cycles(gap)
        await c.push(0, [0xC3])
        await c.cycles(500)
        want += [0x55, 0xC3]
    got = uart.decode(line, 2.4e6)
    assert [f["data"] for f in got] == want


@cocotb.test()
async def tx_break(dut):
    c, line = await talker(dut, 1e6, first=[0x41, 0x8000, 0x9FFF, 0x42])
    await Timer(50, "us")
    a = line.after(0, 0)
    low = line.after(a + 9_500_000, 0)
    high = line.after(low, 1)
    assert 9.9 <= (high - low) / 1e6 < 10.1
    assert [f["data"] for f in uart.decode(line, 1e6, start=high)] == [0x42]


@cocotb.test()
@cocotb.parametrize(bits=[5, 6, 7, 8, 9], parity=list(PAR), off=[-0.03, 0.03])
async def rx_format(dut, bits, parity, off):
    c = await listener(dut, 3e6, bits, parity)
    data = sample(bits, 14)
    await uart.send_any(lambda v: c.set_ui(0, v), data, 3e6 * (1 + off), bits, parity)
    assert await c.drain(1, len(data)) == data
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(baud=[9600, 115200, 921600, 4000000, 5000000, 6000000, 7500000])
async def rx_rate(dut, baud):
    c = await listener(dut, baud)
    res = []
    for off in (0, 0.03, -0.03):
        data = sample(8, 1 if baud < 1e5 else 14, off)
        await Timer(random.Random(baud).randint(0, CLK_PS), "ps")
        await uart.send_any(lambda v: c.set_ui(0, v), data, baud * (1 + off))
        await Timer(round(3e12 / baud), "ps")
        got = [v for v in await c.pull(1, 16) if v is not None]
        res.append(got == data)
    assert all(res)
    if baud <= 6e6:                 # above that a start bit is checked one clock late
        assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(parity=["none", "even"])
async def rx_errors(dut, parity):
    baud = 1e6
    c = await listener(dut, baud, 8, parity)

    async def send(data, flaw=None):
        await uart.send_any(lambda v: c.set_ui(0, v), data, baud, 8, parity, 1, flaw)

    await send([0x31, 0x32])
    await send([0x33], "stop")
    await Timer(2, "us")
    await send([0x34])
    if parity != "none":
        await send([0x35], "parity")
        await send([0x36])
    c.set_ui(0, 0)                  # a break of 25 bits gives one word
    await Timer(25, "us")
    c.set_ui(0, 1)
    await Timer(1, "us")
    await send([0x37])
    for ns in (20, 200, 400):       # dips under half a bit give none
        c.set_ui(0, 0)
        await Timer(ns, "ns")
        c.set_ui(0, 1)
        await Timer(1, "us")
    await send([0x00, 0xFF])
    want = [0x31, 0x32, 0x33 | FRAMING, 0x34]
    if parity != "none":
        want += [0x35 | PARITY, 0x36]
    want += [BREAK, 0x37, 0x00, 0xFF]
    got = [v for v in await c.pull(1, 16) if v is not None]
    assert got == want
    assert (await c.status())["late"] == 0


@cocotb.test()
async def rx_overrun_is_seen(dut):
    """a host too slow to read finds late set"""
    c = await listener(dut, 3e6)
    await uart.send_any(lambda v: c.set_ui(0, v), sample(8, 16), 3e6)
    assert (await c.status())["late"] == 0
    await uart.send_any(lambda v: c.set_ui(0, v), sample(8, 4), 3e6)
    assert (await c.status())["late"] != 0
