# SPDX-License-Identifier: Apache-2.0
"""em4305 tags in a 125 kHz field, a bit of a command has 32 cycles and a field stop makes a 0

a first stop has 55 cycles, a 0 has 18 cycles of field and 14 without, or up to 23
"""

import random

import cocotb
from cocotb.triggers import First, Timer

import test_t55xx
from chip import fresh
from pulse import collect, now, start_all, trace_uo, us
from test_em4100 import bits as card
from test_em4100 import tag as manchester

r = random.Random(4)
READ, WRITE, PROTECT, LOGIN = (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 0, 1)
GOOD, BAD = [0, 0, 0, 0, 1, 0, 1, 0], [0, 0, 0, 0, 0, 0, 0, 1]
CARD = 0x5E3A096533


def low_first(v, n):
    return [v >> i & 1 for i in range(n)]


def number(bits):
    return sum(b << i for i, b in enumerate(bits))


def even(bits):
    return [*bits, sum(bits) % 2]


def data(v):
    """4 rows of 8 bits and a parity, then parities of columns and a 0"""
    rows = [low_first(v >> i, 8) for i in (0, 8, 16, 24)]
    return [b for row in rows for b in even(row)] + [sum(c) % 2 for c in zip(*rows)] + [0]


def command(code, word=None, v=None):
    return ([0] + even(code) + (even(low_first(word, 6)) if word is not None else [])
            + (data(v) if v is not None else []))


class Tag:
    """counts cycles of a field on uo0, and answers on ui0"""

    def __init__(self, c, cycle, rate):
        self.c, self.cycle, self.rate = c, cycle, rate
        self.out = trace_uo(c, 0)

    async def rise(self, limit=1e6):
        """a next cycle starts, or none in so many"""
        end = now() + limit * self.cycle
        for v in (0, 1):
            while self.c.uo(0) != v:
                if now() >= end:
                    return False
                await First(self.c.dut.uo_out.value_change, Timer(max(1, round((end - now()) * 1e6)), "ps"))
                await Timer(1, "ns")
        return True

    async def hear(self, bits):
        while await self.rise(40):
            pass
        for i, b in enumerate(bits):
            assert await self.rise()
            on = 1
            while on < 32 and await self.rise(3):
                on += 1
            assert on == 32 if b else 17 <= on < 32, f"bit {i} has {on} cycles"
        stops = [(t2 - t) / self.cycle for (t, v), (t2, _) in zip(self.out.edges, self.out.edges[1:]) if not v]
        stops = [n for n in stops if n > 2][-1 - bits[:-1].count(0):]
        assert 54.9 < stops[0] < 56 and all(14 <= n < 23 for n in stops[1:]), f"{stops}"

    async def answer(self, bits, wait=73):
        await us(wait * self.cycle)
        await manchester(self.c, 0, bits, self.rate * self.cycle, 0.05)
        self.c.set_ui(0, 1)


class Reader(test_t55xx.Reader):
    async def say(self, bits, stop=14):
        await us(55 * self.cycle)
        for b in bits:
            await self.on(32 if b else 18)
            await us((1 - b) * stop * self.cycle)
        self.start = len(self.out.edges)

    async def hears(self, *parts, rate=16, wait=120):
        """what a tag sends, it puts no load on its coil between two parts"""
        await self.on(wait + rate * sum(map(len, parts)))
        for bits in parts:
            halves = [v for b in bits for v in (1 - b, b)]
            want = [(i / 2, v) for i, (u, v) in enumerate(zip([1] + halves, halves)) if u != v]
            edges = self.out.edges[self.start:self.start + len(want)]
            for (t, v), (at, level) in zip(edges, want, strict=True):
                t = (t - edges[0][0]) / self.cycle / rate + want[0][0]
                assert v == level and abs(t - at) < 0.01, f"{v} at {t:.3f}, wanted {level} at {at}"
            self.start += len(want) + 1 - bits[-1]


@cocotb.test()
async def real_rate(dut):
    """our reader writes a word into a tag, while our tag tells its serial number, both with 64 cycles a bit"""
    c = await fresh(dut)
    c.set_ui(1, 0)
    await start_all(c, "em4305_ctrl", ("em4305_tag", {"ui0": "ui1", "uo0": "uo1"}))
    tag, reader = Tag(c, 8, 64), Reader(c, trace_uo(c, 1), 8, 1)

    async def other():
        await reader.on(300)
        await reader.say(command(READ, 1))
        await reader.hears(GOOD + data(0x12345678), rate=64)

    job = cocotb.start_soon(other())
    await us(3300)                                          # a tag wakes up
    heard = cocotb.start_soon(tag.hear(command(WRITE, 5, 0xCAFE1234)))
    await c.push(0, [number(WRITE) + 16 * 5, 0x1234, 0xCAFE])
    await heard
    await tag.answer(GOOD, 1352)
    assert await collect(c, 1, 1) == [0x100]
    await job
    assert (await c.status())["late"] == 0


@cocotb.test()
async def reader(dut):
    """in a field 5 times faster, with 16 cycles a bit"""
    c = await fresh(dut)
    await c.run("em4305_ctrl", CYCLE=96, BIT=16 * 96, WAIT=12000)
    tag = Tag(c, 1.6, 16)
    secret = r.getrandbits(32)
    await us(700)

    async def ask(bits, words, answer, want, wait=73):
        heard = cocotb.start_soon(tag.hear(bits))
        await c.push(0, words)
        await heard
        await tag.answer(answer, wait)
        assert await collect(c, 1, len(want)) == want
        assert await c.pull(1) == [None]

    halves = lambda v: [v & 0xFFFF, v >> 16]
    await ask(command(LOGIN, v=secret), [4, *halves(secret)], BAD, [0x200])
    await ask(command(LOGIN, v=secret), [4, *halves(secret)], GOOD, [0x100])
    await ask(command(PROTECT, v=0x20), [3, 0x20, 0], GOOD, [0x100], 1613)      # 12.9 ms, slowest of all
    for v in (0, 0xFFFFFFFF, r.getrandbits(32)):
        await ask(command(WRITE, 13, v), [2 + 16 * 13, *halves(v)], GOOD, [0x100])
        await ask(command(READ, 13), [1 + 16 * 13], GOOD + data(v), [*halves(v), 0x100])
    good, wrong = data(v), halves(v)
    for at in (8, 38, 44):                                  # parity of a row, of a column, and a last 0
        await ask(command(READ, 8), [1 + 16 * 8], GOOD + good[:at] + [1 - good[at]] + good[at + 1:], [*wrong, 0x200])
    await ask(command(READ, 0), [1], GOOD + good[:30], [wrong[0], 0x200])       # cut short
    await ask(command(READ, 2), [1 + 16 * 2], BAD, [0x200])
    await ask(command(READ, 5), [1 + 16 * 5], [], [0x300])  # nobody there
    assert (await c.status())["late"] == 0


async def begin(dut):
    """a field 4 times faster, and a tag that stores a word in 40 cycles"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("em4305_tag", GAP=360, PAUSE=20, STORE=40)
    reader = Reader(c, trace_uo(c, 0), 2)
    await reader.on(300)
    return c, reader


FAST = 0x00018047       # 16 cycles a bit, manchester, sends words 5 and 6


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
