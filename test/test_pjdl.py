# SPDX-License-Identifier: Apache-2.0

import cocotb

from board import now
from pjdl import Device, packet, setup
from pulse import collect, us

SENT = [packet(44, 11, [0x00, 0x55, 0xFF]), packet(44, 11, [0x80]), packet(0, 11, [0x01], ack=False)]


@cocotb.test()
@cocotb.parametrize(mode=[1, 2, 3, 4])
async def sends(dut, mode):
    """one frame gets an answer, one gets none and one is for all"""
    c, b = await setup(dut, mode, "pjdl_tx")
    other = Device(b, 0, mode)
    answered, silent, free = SENT
    job = cocotb.start_soon(other.hear(answer=6))
    await c.push(0, answered[:-1] + [answered[-1] | 0x300])
    assert await job == answered
    assert await collect(c, 1, 1) == [6]

    await c.push(0, silent[:-1] + [silent[-1] | 0x300])
    await other.us(100)
    await other.byte(0xFF)                                  # someone else is faster
    b.drive(0, None)
    end = now()
    job = cocotb.start_soon(other.hear())
    await b.rise(0)
    quiet = (now() - end) / 1e6
    assert 1 <= quiet / (other.pad + 9 * other.bit + other.latency) <= 1.3
    assert await job == silent
    assert await collect(c, 1, 1) == [0x100]

    job = cocotb.start_soon(other.hear())
    await c.push(0, free[:-1] + [free[-1] | 0x100])
    assert await job == free
    await us(400)
    assert not b.level[0] and now() - b.since[0] > 300e6, "nobody asked for an answer"
    assert not b.clashes
    assert (await c.status())["late"] == 0
