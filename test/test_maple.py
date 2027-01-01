# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

from board import Board
from chip import fresh, program
from maple import Far, packet
from pulse import us

STATE, INFO = 59, 66    # where a device finds its answers
r = random.Random(9)
INPUTS = [0, 0, 0, 1, 0xFF, 0xFF, 0x00, 0xFF, 0x80, 0x80, 0x80, 0x80]
ABOUT = [0, 0, 0, 1] + [0xFF] * 4 + r.choices(range(256), k=104)
SAVE = r.choices(range(256), k=32)


async def setup(dut, role, step, gap=0):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    prog = program("maple")
    await c.load(prog)
    await c.go(prog.labels[role])
    return c, b, Far(b, step, gap)


async def heard(c):
    """bytes of a packet from our chip up to its verdict"""
    out = []
    for _ in c.polls(100):
        out += [v for v in await c.pull(1, 8) if v is not None]
        if out and out[-1] >= 0x100:
            return out
    raise AssertionError(f"no end after {out}")


@cocotb.test()
@cocotb.parametrize(step=[125, 160])
async def device(dut, step):
    """a console finds our chip on two ports, broken packets and those for others stay unanswered"""
    c, b, console = await setup(dut, "pad", step)
    pairs = lambda d: [lo | hi << 8 for lo, hi in zip(d[::2], d[1::2])]
    await c.write(STATE, pairs(INPUTS))
    await c.write(INFO, pairs(ABOUT))
    look, wrong = packet(0x60, 0x40, 9, [0, 0, 0, 1]), packet(0x20, 0x00, 1)
    wrong[-1] ^= 0x10
    for ask, answer in ((packet(0x20, 0x00, 1), packet(0x00, 0x20, 5, ABOUT)),
                        (look, packet(0x40, 0x60, 8, INPUTS)),
                        (packet(0x20, 0x00, 11), packet(0x00, 0x20, 0xFD)),
                        (wrong, None),
                        (packet(0x01, 0x00, 1), None)):
        await console.say(ask)
        assert await console.hear() == answer
    await console.say(look[:7], whole=False)
    assert await console.hear(400) is None
    await console.say(look)
    assert await console.hear() == packet(0x40, 0x60, 8, INPUTS)
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize((("step", "gap"), [(125, 0), (250, 130000)]))
async def console(dut, step, gap):
    """our chip asks an outside device, which answers without pauses or with 130 us between groups"""
    c, b, pad = await setup(dut, "port", step, gap)

    async def ask(data, answer, whole=True):
        hears = cocotb.start_soon(pad.hear())
        await c.push(0, data)
        assert (await hears)[:-1] == data
        await us(60)
        cocotb.start_soon(pad.say(answer, whole))
        return await heard(c)

    about = packet(0x00, 0x20, 5, ABOUT if gap else ABOUT[:20])
    assert await ask([0, 0x00, 0x20, 1], about) == about[:-1] + [0x100]
    state = packet(0x00, 0x20, 8, INPUTS)
    assert await ask([1, 0x00, 0x20, 9, 0, 0, 0, 1], state) == state[:-1] + [0x100]
    done = packet(0x00, 0x01, 7)
    assert await ask([8, 0x00, 0x01, 12, *SAVE], done) == done[:-1] + [0x100]
    wrong = state[:-1] + [state[-1] ^ 1]
    assert await ask([1, 0x00, 0x20, 9, 0, 0, 0, 1], wrong) == state[:-1] + [0x200]
    assert await ask([0, 0x00, 0x20, 1], state[:9], whole=False) == state[:9] + [0x200]
    assert await ask([0, 0x00, 0x20, 1], done) == done[:-1] + [0x100]
    assert not b.clashes
    assert (await c.status())["late"] == 0
