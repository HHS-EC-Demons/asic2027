# SPDX-License-Identifier: Apache-2.0

import cocotb

import cec
from pulse import collect, us
from test_cec import setup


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
