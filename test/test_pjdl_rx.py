# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

from pjdl import Device, packet, setup
from pulse import collect

GOOD = packet(44, 11, [random.Random(44).randrange(256)])


async def send(other, frame, wants=True):
    await other.us(other.pad + 10 * other.bit + other.latency)
    return await other.send(frame, wants)


@cocotb.test()
@cocotb.parametrize((("mode", "rate", "stretch"), [(1, 1.02, 10), (1, 0.98, -3), (2, 1, 0), (3, 1, 0)]))
async def answers(dut, mode, rate, stretch):
    """a sender with its clock 2 percent off and its pads too long or too short, then two faster modes"""
    c, b = await setup(dut, mode, "pjdl_rx")
    other = Device(b, 0, mode, rate, stretch)
    for frame in packet(44, 11, [0x00, 0x77, 0xFF]), GOOD:
        assert await send(other, frame) == 6
        assert await collect(c, 1, len(frame) + 1) == frame + [0x100]
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def stays_silent(dut):
    """frames for others and for all, a wrong crc, a frame cut short, and one which wants no answer"""
    c, b = await setup(dut, 4, "pjdl_rx")
    other = Device(b, 0, 4)
    assert await send(other, packet(45, 11, [0x77])) is None
    free = packet(0, 11, [0x5A], ack=False)
    assert await send(other, free) is None
    bad = GOOD[:-1] + [GOOD[-1] ^ 0x80]
    assert await send(other, bad) is None
    assert await collect(c, 1, 16) == free + [0x100] + bad + [0x200]
    assert await send(other, GOOD[:5], wants=False) is None
    assert await send(other, GOOD, wants=False) is None
    assert await collect(c, 1, 14) == GOOD[:5] + [0x200] + GOOD + [0x100]
    assert await send(other, GOOD) == 6
    assert await collect(c, 1, 8) == GOOD + [0x100]
    assert not b.clashes
    assert (await c.status())["late"] == 0
