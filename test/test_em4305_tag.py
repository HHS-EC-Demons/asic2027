# SPDX-License-Identifier: Apache-2.0
"""our em4305 tag alone, in a field 4 times faster"""

import random

import cocotb

from chip import fresh
from pulse import trace_uo
from test_em4100 import bits as card
from test_em4305 import BAD, GOOD, LOGIN, READ, WRITE, Reader, command, data, low_first, number

r = random.Random(4)
CARD = 0x5E3A096533
FAST = 0x00018047       # 16 cycles a bit, manchester, sends words 5 and 6


async def begin(dut):
    """this tag stores a word in 40 cycles"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("em4305_tag", GAP=360, PAUSE=20, STORE=40)
    reader = Reader(c, trace_uo(c, 0), 2)
    await reader.on(300)
    return c, reader


@cocotb.test()
async def card_words(dut):
    """a tag becomes a card, which sends two words again and again"""
    c, reader = await begin(dut)
    first, second = card(CARD)[:32], card(CARD)[32:]
    await reader.say(command(WRITE, 4, FAST))
    await reader.hears(GOOD)                                # new settings count at once
    await reader.say(command(WRITE, 5, number(first)))
    await reader.hears(GOOD)
    await reader.say(command(WRITE, 6, number(second)), stop=23)
    await reader.hears(GOOD, card(CARD) * 2 + [1])
    await reader.say(command(READ, 6), stop=23)
    await reader.hears(GOOD + data(number(second)), first)
    for v in (0, 0xFFFFFFFF):
        await reader.say(command(WRITE, 13, v))
        await reader.hears(GOOD, first)
        await reader.say(command(READ, 13))
        await reader.hears(GOOD + data(v), first)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def refusals(dut):
    """parities, a password which nobody can read, and settings which ask for a login"""
    c, reader = await begin(dut)
    secret = r.getrandbits(32)

    async def say(bits, *answers):
        await reader.say(bits)
        await reader.hears(*answers)

    flip = lambda bits, at: bits[:at] + [1 - bits[at]] + bits[at + 1:]
    await say(command(WRITE, 4, FAST), GOOD)
    await say(command(WRITE, 5, 0xA5A5A5A5), GOOD, low_first(0xA5A5A5A5, 32))
    default = low_first(0xA5A5A5A5, 32)
    write = command(WRITE, 5, 0)
    for at in (11, 20, 50, 56):                             # parity of a word number, a row and a column, last 0
        await say(flip(write, at), BAD, default)
    await say(flip(command(READ, 5), 4)[:5], default)       # an unknown command has no answer
    await say(flip(command(READ, 5), 11), BAD, default)
    await say(command(WRITE, 1, 0), BAD)                    # serial number
    await say(command(WRITE, 2, secret), BAD)               # a new password needs a login
    await say(command(LOGIN, v=1), BAD)
    await say(command(LOGIN, v=0), GOOD)
    await say(command(WRITE, 2, secret), GOOD)
    await say(command(READ, 2), BAD)
    await say(command(WRITE, 4, FAST | 0x140000), GOOD)     # reads and writes ask for a login from now on
    await c.stop()
    await c.go()                                            # as after a time without field
    await reader.on(100)
    await say(command(WRITE, 5, 0), BAD)
    await say(command(READ, 5), BAD)
    await say(command(READ, 1), GOOD + data(0x12345678))
    await say(command(LOGIN, v=secret), GOOD)
    await say(command(READ, 5), GOOD + data(0xA5A5A5A5))
    assert (await c.status())["late"] == 0
