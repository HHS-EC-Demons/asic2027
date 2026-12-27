# SPDX-License-Identifier: Apache-2.0

import cocotb

from board import Board
from chip import fresh
from pulse import collect, us
from usb_pd import CABLE, GOOD, RESET, Port, header

CAPS = [0x912C, 0x0A01, 0xD12C, 0x0002, 0xC0C8, 0x0003, 0x0000, 0xFFFF]   # 5 v 3 a, 9 v 3 a, 12 v 2 a, any
REQUEST = [0xB12C, 0x1304]


async def setup(dut, rate=300, **defs):
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("usb_pd", **defs)
    return c, b, Port(b, rate)


async def gives(port, words, answer):
    """our chip answers between 25 and 195 us after a message"""
    await port.say(words)
    end = port.end
    assert await port.hear() == answer
    assert 25e6 <= port.start - end <= 195e6


async def takes(port, words, answer, rest=30):
    """our chip sends words, which get an answer after rest us"""
    assert await port.hear() == words
    await us(rest - 23)
    await port.say(answer)


async def finish(c, b):
    assert await c.pull(1) == await c.pull(2) == [None]
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(rate=[270, 330])
async def sink(dut, rate):
    """a source at both limits of bit rate offers, our chip asks, source agrees"""
    c, b, port = await setup(dut, rate)
    offer = [header(1, 0, 4, 1, 1)] + CAPS
    await gives(port, offer, [header(GOOD, 0)])
    assert await collect(c, 1, 9, every=5) == offer
    ask = [header(2, 0, 1)] + REQUEST
    await c.push(0, ask)
    await takes(port, ask, [header(GOOD, 0, 0, 1, 1)])
    assert await collect(c, 2, 1, every=5) == [0]
    for number, kind in (1, 3), (2, 6):
        message = [header(kind, number, 0, 1, 1)]
        await gives(port, message, [header(GOOD, number)])
        assert await collect(c, 1, 1, every=5) == message
    await finish(c, b)


@cocotb.test()
async def source(dut):
    """an offer gets lost once, then a wrong number and a slow answer, last message is never answered"""
    c, b, port = await setup(dut, SOURCE=1)
    offer = [header(1, 5, 1, 1, 1)] + CAPS[:2]
    await c.push(0, offer)
    assert await port.hear() == offer
    await takes(port, offer, [header(GOOD, 4)])
    await takes(port, offer, [header(GOOD, 5)], rest=195)
    assert await collect(c, 2, 1, every=5) == [0]
    ask = [header(2, 7, 1)] + REQUEST
    await gives(port, ask, [header(GOOD, 7, 0, 1, 1)])
    assert await collect(c, 1, 3, every=5) == ask
    accept = [header(3, 6, 0, 1, 1)]
    await c.push(0, accept)
    for _ in range(3):
        assert await port.hear() == accept
    assert await port.hear() is None
    assert await collect(c, 2, 1, every=5) == [1]
    await finish(c, b)


@cocotb.test()
async def refuses(dut):
    """a wrong crc, a short message, one for a cable and a spike get no answer, hard resets go both ways"""
    c, b, port = await setup(dut)
    message = [header(7, 3, 0, 1, 1)]
    for broken in {"spoil": 0x10000}, {"cut": 130}, {"start": CABLE}, {"cut": 5}:
        await port.say(message, **broken)
        assert await port.hear(250) is None
    await port.say(start=RESET)
    assert await collect(c, 2, 1, every=5) == [2]
    await gives(port, message, [header(GOOD, 3)])
    assert await collect(c, 1, 1, every=5) == message
    await c.push(0, [0])
    assert await port.hear() == RESET
    assert await collect(c, 2, 1, every=5) == [0]
    await finish(c, b)
