# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

from ac97 import Codec
from board import Board
from chip import fresh
from pulse import collect, us

SOUND = [0x0000, 0xFFFF, 0x8000, 0x7FFF, 0x0001, 0x5555] + random.Random(3).choices(range(1 << 16), k=10)
pairs = lambda words: list(zip(words[::2], words[1::2]))


@cocotb.test()
@cocotb.parametrize((("high", "delay"), [(36, 1), (45, 15)]))
async def controller(dut, high, delay):
    """registers wait for a codec to wake up, then sound goes both ways without a gap"""
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    codec = Codec(b, high, delay)
    await c.run("ac97")
    await c.push(0, [0x0200, 0x0808, 0x8200, 0, 0xFC00, 0])
    assert await collect(c, 1, 4, every=5, limit=1000) == [0x02, 0x0808, 0x7C, 0x4352]
    assert codec.regs[0x02] == 0x0808
    codec.record = pairs(SOUND[::-1])
    await c.push(2, SOUND)
    assert await collect(c, 3, 16, every=1, limit=1000) == SOUND[::-1]
    await us(60)            # sound for a codec lags behind by up to 3 frames
    first = codec.played[0][0]
    assert codec.played == [(first + i, *pair) for i, pair in enumerate(pairs(SOUND))]
    assert await c.pull(1) == await c.pull(3) == [None]
    assert not b.clashes
    assert (await c.status())["late"] == 0
