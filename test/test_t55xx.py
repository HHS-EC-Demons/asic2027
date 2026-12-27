# SPDX-License-Identifier: Apache-2.0
"""t5557 and t5577 tags, a 125 kHz field stops for 8 to 30 cycles after each bit

16 to 31 cycles of field are a 0, 48 to 63 a 1, and more than 64 end a command
"""

import random

import cocotb

from chip import fresh
from pulse import start_all, trace_uo, us
from test_em4100 import bits as card

r = random.Random(2)
USUAL, SHORT, LONG = (15, 10, 24, 56), (10, 8, 17, 49), (50, 30, 31, 63)    # first gap, others, a 0 and a 1
CARD = 0x5E3A096533


def high_first(v, n):
    return [v >> i & 1 for i in reversed(range(n))]


def number(bits):
    return int("".join(map(str, bits)), 2)


def command(block, data=None, lock=0, password=None):
    """reads a block when there is no data"""
    return ([1, 0] + (high_first(password, 32) if password is not None else []) + [lock]
            + (high_first(data, 32) if data is not None else []) + high_first(block, 3))


class Reader:
    """makes a field for a tag, sends commands and hears answers"""

    def __init__(self, c, out, cycle, pin=0):
        self.c, self.out, self.cycle, self.pin = c, out, cycle, pin

    async def on(self, cycles):
        for i in range(2 * cycles):
            self.c.set_ui(self.pin, 1 - i % 2)
            await us(self.cycle / 2)

    async def say(self, bits, times=USUAL):
        first, gap, zero, one = times
        await us(first * self.cycle)
        for b in bits:
            await self.on(one if b else zero)
            await us(gap * self.cycle)
        self.start = len(self.out.edges)

    async def hears(self, bits, rate, wait=100):
        """a 1 is low then high, and a tag has no clock of its own"""
        halves = [v for b in bits for v in (1 - b, b)]
        want = [(i / 2, v) for i, (u, v) in enumerate(zip([1] + halves, halves)) if u != v]
        await self.on(wait + rate * len(bits))
        edges = self.out.edges[self.start:]
        assert len(edges) >= len(want), f"{len(edges)} of {len(want)} edges"
        for (t, v), (at, level) in zip(edges, want):
            t = (t - edges[0][0]) / self.cycle / rate + want[0][0]
            assert v == level and abs(t - at) < 0.01, f"{v} at {t:.3f}, wanted {level} at {at}"


@cocotb.test()
async def real_rate(dut):
    """our programmer writes a block, while our tag sends a block with 64 cycles a bit"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    await start_all(c, "t55xx_ctrl", ("t55xx_tag", {"uo0": "uo1"}))
    out = trace_uo(c, 0)
    bits = command(0, 0x00148040)
    await c.push(0, [38] + [number((bits + [0] * 10)[i:i + 16]) for i in (0, 16, 32)] + [0])
    reader = Reader(c, trace_uo(c, 1), 8)
    await reader.on(30)
    await reader.say(command(1))
    await reader.hears(high_first(0xFF800000, 32), 64)
    await us(2500)
    rises = [t for t, v in out.edges[1:] if v]
    runs, gaps = [1], []                                    # cycles on and off
    for a, b in zip(rises, rises[1:]):
        if b - a < 8.02:
            assert b - a > 7.98
            runs[-1] += 1
        else:
            gaps.append((b - a) / 8 - 1)
            runs.append(1)
    assert 10 <= gaps[0] <= 50 and all(8 <= g <= 30 for g in gaps[1:39])
    assert [0 if 16 <= n <= 31 else 1 if 48 <= n <= 63 else n for n in runs[1:39]] == bits
    assert runs[39] > 64 + 700 and len(gaps) == 40          # 5.6 ms to store a block, then a gap alone
    assert (await c.status())["late"] == 0


async def begin(dut):
    """a field 5 times faster, and a tag that stores a block in 20 cycles"""
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("t55xx_tag", GAP=288, STORE=20)
    reader = Reader(c, trace_uo(c, 0), 1.6)
    await reader.on(30)
    return c, reader


async def block(c, n):
    high, low = await c.read(2 * n, 2)
    return high << 16 | low


@cocotb.test()
async def blocks(dut):
    """a tag becomes a card with 16 cycles a bit"""
    c, reader = await begin(dut)
    first, second = number(card(CARD)[:32]), number(card(CARD)[32:])
    for n, data, times in ((0, 0x00048040, USUAL), (1, first, SHORT), (2, second, LONG)):
        await reader.say(command(n, data), times)
        await reader.hears(high_first(data, 32) * 2, 16)    # sends a new block again and again
    await reader.say([])                                    # one gap, then all blocks up to 2
    await reader.hears(card(CARD) * 2 + [1], 16)
    await reader.say(command(1))
    await reader.hears(high_first(first, 32) * 2, 16)
    await reader.say(command(5, 0xFFFFFFFF, lock=1))
    await reader.hears([1] * 33, 16)
    await reader.say(command(5, 0))                         # locked for ever
    await reader.hears(card(CARD), 16)
    assert await block(c, 5) == 0xFFFFFFFF
    assert (await c.status())["late"] == 0


@cocotb.test()
async def refusals(dut):
    """a tag stores nothing and sends all blocks after a broken command or a wrong password, with 8 cycles a bit"""
    c, reader = await begin(dut)
    secret, data = r.getrandbits(32), r.getrandbits(32)

    async def say(bits, answer, times=SHORT):
        await reader.say(bits, times)
        await reader.hears(high_first(answer, 32) * 2, 8)

    await say(command(0, 0x00008020), 0x00008020)
    await say(command(1, data), data)
    for bits in (command(1, 0)[:-1], command(1, 0) + [0], [1, 1] + command(1, 0)[2:], [0, 0]):
        await say(bits, data)
    await say(command(1, 0), data, times=(15, 10, 24, 40))  # 40 cycles are no bit
    await say(command(7, secret), secret)
    await say(command(0, 0x00008030), 0x00008030)           # now commands need a password
    await say(command(1, 0), data)
    await say(command(1, 0, password=secret ^ 1), data)
    await say(command(1, 0, password=secret ^ 1 << 31), data)
    await say(command(7, password=secret), secret)
    await say(command(2, ~data & 0xFFFFFFFF, password=secret), ~data & 0xFFFFFFFF)
    assert [await block(c, n) for n in (0, 1, 7)] == [0x00008030, data, secret]
    assert (await c.status())["late"] == 0
