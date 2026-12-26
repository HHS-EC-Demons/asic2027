# SPDX-License-Identifier: Apache-2.0

import cocotb

import cec
from chip import fresh
from pulse import Line, collect, start_all, us


async def setup(dut):
    """initiator on uio0 and a follower at address 4 on uio1, each with its own outside device"""
    c = await fresh(dut)
    lines = Line(c, 0), Line(c, 1)
    await start_all(c, "cec_ctrl", ("cec_target", {"uio0": "uio1", 1: 2}))
    return c, *lines


@cocotb.test()
async def both_roles(dut):
    c, a, b = await setup(dut)
    heard = cocotb.start_soon(cec.follow(a, [4]))
    acks = cocotb.start_soon(cec.send(b, [0x04, 0x82], cec.LONG))
    await c.push(0, [0x04, 0x36 | 0x100])
    assert await acks == [0, 0]
    assert await heard == [0x04, 0x36]
    await us(1500)
    assert await collect(c, 1, 2) == [0, 0]
    assert await collect(c, 2, 2) == [0x04, 0x182]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def refusals(dut):
    c, a, b = await setup(dut)

    async def follower():
        assert await cec.send(b, [0x04, 0x36], cec.SHORT, stop_after=5) is None
        await us(3000)
        assert await cec.send(b, [0x05], cec.SHORT) == [1]      # for somebody else
        assert await cec.send(b, [0x0F], cec.SHORT) == [1]      # for all, so nobody acks

    other = cocotb.start_soon(follower())
    await c.push(0, [0xF4, 0x36 | 0x100])
    # another device starts with us, and its lower address wins
    await a.wait(0)
    await cec.send(a, [0x04], cec.TYPICAL, stop_after=2)
    assert await collect(c, 1, 1) == [2]
    await c.push(0, [0xF5 | 0x100])
    assert await cec.follow(a, [4]) == [0xF5]
    await us(1500)
    assert await collect(c, 1, 1) == [1]
    await other
    assert await collect(c, 2, 1) == [0x10F]
    assert await c.pull(2) == [None]
    assert (await c.status())["late"] == 0
