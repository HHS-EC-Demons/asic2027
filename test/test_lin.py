# SPDX-License-Identifier: Apache-2.0
"""chip as lin commander"""

import cocotb

import lin
import uart
from chip import CLK_PS, fresh

CLASSIC, SEND = 0x1000, 0x2000
GOOD, BAD, NONE, CLASH = 0x100, 0x200, 0x400, 0x800


async def setup(dut, baud, off=0):
    c = await fresh(dut)
    bus = lin.Bus(c, dut)
    node = lin.Node(bus, baud * (1 + off))
    await c.run("lin_cmd", BIT=round(1e12 / baud / CLK_PS))
    return c, bus, node


async def ask(c, node, word, answer, flaw=None):
    """answer one header, and return what host reads"""
    await c.push(0, [word])
    n = await node.heard_header()
    await node.bits(1)
    await node.send(answer, flaw)
    got = []
    while not got or got[-1] < 0x100:
        got += await c.drain(1, 1)
    return n, got


@cocotb.test()
async def header_shape(dut):
    c, bus, node = await setup(dut, 19200)
    await c.push(0, [0x2A | 0x100])
    assert await node.heard_header() == lin.pid(0x2A)
    bit = 1e12 / 19200
    fall = bus.line.after(0, 0)
    rise = bus.line.after(fall, 1)
    start = bus.line.after(rise, 0)
    assert 13 <= (rise - fall) / bit < 15
    assert 1 <= (start - rise) / bit < 3
    got = uart.decode(bus.line, 19200, start=rise)
    assert [f["data"] for f in got] == [0x55, lin.pid(0x2A)]
    assert max(f["error"] for f in got) < 0.005 * 10 + 0.001     # 0.5 percent of rate
    assert (got[-1]["at"] - fall) / bit + 10 < 47.6
    assert await c.drain(1, 1, 5000) == [NONE]


@cocotb.test()
@cocotb.parametrize(off=[-0.02, 0.02])
async def hears_answers(dut, off):
    c, bus, node = await setup(dut, 19200, off)
    for n, data, classic in ((0x10, [0xFF, 0xFF, 0x03], 0), (0x3D, [0x81], CLASSIC)):
        p = lin.pid(n)
        check = lin.checksum(data if classic else [p] + data)
        want = n | len(data) << 8 | classic
        assert await ask(c, node, want, data + [check]) == (p, data + [GOOD])
    assert (await c.status())["late"] == 0


@cocotb.test()
async def bad_answers(dut):
    c, bus, node = await setup(dut, 19200)
    p = lin.pid(5)
    check = lin.checksum([p, 7])
    assert await ask(c, node, 0x105, [7, check ^ 4]) == (p, [7, BAD])
    assert await ask(c, node, 0x105, [7]) == (p, [7, NONE])
    assert await ask(c, node, 0x105, [7], "stop") == (p, [NONE])
    assert await ask(c, node, 0x105, [7, check]) == (p, [7, GOOD])


@cocotb.test()
async def sends_data(dut):
    c, bus, node = await setup(dut, 19200)
    data = [0x12, 0xFE, 0x80]
    await c.push(0, [0x301 | SEND] + data)
    assert await c.drain(1, 1, 5000) == [GOOD]
    rise = bus.line.after(bus.line.after(0, 0), 1)
    p = lin.pid(1)
    got = uart.decode(bus.line, 19200, start=rise)
    assert [f["data"] for f in got] == [0x55, p] + data + [lin.checksum([p] + data)]
    assert all(f["stop"] for f in got)
    # another node pulls low against a one
    await c.push(0, [0x101 | SEND, 0xFF])
    await node.heard_header()
    await node.bits(5)
    node.set(0)
    await node.bits(1)
    node.set(1)
    assert await c.drain(1, 1, 5000) == [CLASH]
    assert (await c.status())["late"] == 0
