# SPDX-License-Identifier: Apache-2.0
"""chip as lin responder, which learns each rate from its sync byte"""

import cocotb
from cocotb.utils import get_sim_time

import lin
import uart
from chip import fresh

SEND, CLASSIC = 0x8000, 0x4000
SENT, BAD, CLASH = 0x100, 0x200, 0x400


async def setup(dut):
    c = await fresh(dut)
    bus = lin.Bus(c, dut)
    await c.run("lin_resp")
    await c.write(0, [0] * 128)
    await c.write(0x12, [SEND | 70 << 4 | 2, 80 << 4 | 3])      # send for 0x12, take for 0x13
    await c.write(0x3D, [SEND | CLASSIC | 70 << 4 | 1])
    await c.write(70, [0xFF, 0x3C])
    return c, bus


async def fetch(bus, node, n, count):
    """send a header, and return chip's answer and its spare time before in bits"""
    await node.header(n)
    end = get_sim_time("ps")
    await node.bits(14 * (count + 1))
    got = uart.decode(bus.line, node.baud, start=end - 1)
    assert all(f["stop"] for f in got)
    assert max(f["error"] for f in got) < 0.02 * 9
    bit = 1e12 / node.baud
    assert (got[0]["at"] - end) / bit >= 0
    assert (got[-1]["at"] - end) / bit + 10 < 14 * (count + 1)
    return [f["data"] for f in got]


@cocotb.test()
@cocotb.parametrize(baud=[19200, 10417, 20000 * 1.005])
async def answers_at_any_rate(dut, baud):
    c, bus = await setup(dut)
    node = lin.Node(bus, baud)
    p = lin.pid(0x12)
    assert await fetch(bus, node, 0x12, 2) == [0xFF, 0x3C, lin.checksum([p, 0xFF, 0x3C])]
    if baud > 15000:
        assert await fetch(bus, node, 0x3D, 1) == [0xFF, lin.checksum([0xFF])]
        assert await c.drain(1, 2) == [0x112, 0x13D]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def takes_data(dut):
    c, bus = await setup(dut)
    node = lin.Node(bus, 19200)
    p = lin.pid(0x13)
    data = [0x00, 0xFF, 0x91]
    await node.header(0x13, low=26, high=6)
    await node.send(data + [lin.checksum([p] + data) ^ 1])
    assert await c.read(80, 3) == [0, 0, 0]
    await node.header(0x13)
    await node.send(data + [lin.checksum([p] + data)])
    await node.bits(1)
    assert await c.read(80, 3) == data
    assert await c.drain(1, 2) == [0x13 | BAD, 0x13]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def ignores_others(dut):
    c, bus = await setup(dut)
    node = lin.Node(bus, 19200)
    p = lin.pid(0x12)
    want = [0xFF, 0x3C, lin.checksum([p, 0xFF, 0x3C])]
    await node.header(0x20)                     # answered elsewhere
    await node.send([0x00, 0x55, 0x80])
    await node.header(0x12, flip=0x40)          # bad id parity
    await node.bits(12)
    await node.header(0x13)                     # cut short by a new header
    await node.send([0x44])
    assert await fetch(bus, node, 0x12, 2) == want
    assert await c.pull(1, 2) == [0x112, None]
    assert await c.read(80, 3) == [0, 0, 0]


@cocotb.test()
async def lets_go_after_a_clash(dut):
    c, bus = await setup(dut)
    node = lin.Node(bus, 19200)
    await node.header(0x12)
    await node.bits(5)
    node.set(0)
    await node.bits(1)
    node.set(1)
    assert await c.drain(1, 1, 5000) == [0x12 | CLASH]
    await node.bits(20)
    assert len(await fetch(bus, node, 0x12, 2)) == 3
