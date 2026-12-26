# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from chip import fresh
from line import Line
from sim_card import Contact

HEAR, SENT, GAVE_UP = 0x100, 0x100, 0x200


async def talk(c, wire):
    """both directions with refusals each way, same for a reader and a card"""
    etu = wire.etu
    # chip sends, outside refuses one character once
    data = [0x3B, 0x00, 0xFF, 0xA4]
    cocotb.start_soon(c.push(0, data))
    starts = []
    for i, want in enumerate(data):
        if i == 1:
            v, good, at = await wire.receive(refuse=True)
            assert (v, good) == (want, True)
            v, good, again = await wire.receive()
            assert 13 <= (again - at) / etu < 14
            at = again
        else:
            v, good, at = await wire.receive()
        assert (v, good) == (want, True)
        starts.append(at)
    assert all(11.95 <= (b - a) / etu < 13.5 for a, b in zip(starts[1:], starts[2:]))
    for t in wire.line.between(starts[-1] - 1, starts[-1] + round(10.5 * etu)):
        off = (t - starts[-1]) / etu
        assert abs(off - round(off)) < 0.2
    assert await c.drain(1, 4) == [SENT] * 4

    # outside sends, chip refuses a character with bad parity
    await c.push(0, [HEAR | 4, 0x90])
    await wire.etus(16)
    assert await wire.send(0x00)
    assert await wire.send(0xFF)
    at = get_sim_time("ps")
    assert not await wire.send(0x6E, spoil=True)
    low = wire.line.after(at + 10.2 * etu, 0)
    high = wire.line.after(low, 1)
    assert 10.3 <= (low - at) / etu <= 10.7
    assert 1 <= (high - low) / etu <= 2
    assert await wire.send(0x6E)
    last = get_sim_time("ps")
    assert await wire.send(0x01)
    # answer comes at least 16 bits after that last start
    v, good, at = await wire.receive()
    assert (v, good) == (0x90, True) and (at - last) / etu >= 16
    assert await c.drain(1, 5) == [0x00, 0xFF, 0x6E, 0x01, SENT]


@cocotb.test()
@cocotb.parametrize(shape=[(31, 6), (31, 10), (372, 6)])
async def reader(dut, shape):
    cycles, half = shape
    c = await fresh(dut)
    wire = Contact(c, dut)
    clk = Line(lambda: c.uo(0), dut.uo_out)
    rst = Line(lambda: c.uo(1), dut.uo_out)
    cocotb.start_soon(clk.run())
    cocotb.start_soon(rst.run())
    await c.run("iso7816", ETU=cycles, HALF=half)
    await Timer(20, "us")
    ups = [t for t, v in zip(clk.times, clk.levels) if v][-41:]
    downs = [clk.after(t, 0) for t in ups[:-1]]
    period = (ups[-1] - ups[0]) / 40
    assert 1e12 / 5.01e6 <= period <= 1e12 / 1e6
    assert all(0.4 <= (d - u) / period <= 0.6 for u, d in zip(ups, downs))
    wire.etu = cycles * period              # a card counts clk
    while rst.after(0, 1) is None:
        await Timer(10, "us")
    assert rst.after(0, 1) - clk.after(0, 1) >= 400 * period
    await talk(c, wire)
    assert (await c.status())["late"] == 0


async def run_clk(c, hz):
    half = round(5e11 / hz)
    while True:
        c.set_ui(0, 1)
        await Timer(half, "ps")
        c.set_ui(0, 0)
        await Timer(half, "ps")


@cocotb.test()
@cocotb.parametrize(shape=[(31, 5e6), (31, 1e6), (93, 3.579545e6)])
async def card(dut, shape):
    cycles, hz = shape
    c = await fresh(dut)
    wire = Contact(c, dut)
    wire.etu = cycles * 1e12 / hz
    cocotb.start_soon(run_clk(c, hz))
    await c.run("iso7816", CARD=1, ETU=cycles)
    await wire.etus(2)
    await talk(c, wire)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def gives_up(dut):
    c = await fresh(dut)
    wire = Contact(c, dut)
    wire.etu = 31 * 12 * 16666
    await c.run("iso7816", ETU=31, HALF=6)
    cocotb.start_soon(c.push(0, [0x77, 0x78]))
    for _ in range(4):
        assert (await wire.receive(refuse=True))[0] == 0x77
    assert (await wire.receive())[0] == 0x78
    assert await c.drain(1, 2) == [GAVE_UP, SENT]
