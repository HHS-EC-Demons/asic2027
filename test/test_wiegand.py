# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh
from pulse import collect, start_all, trace_uo, us


def to_bits(facility, card):
    """even parity over first 12 bits, 24 bits, odd parity over last 12"""
    v = [(facility << 16 | card) >> i & 1 for i in reversed(range(24))]
    return [sum(v[:12]) % 2] + v + [1 - sum(v[12:]) % 2]


async def pulse(c, pins, width):
    for p in pins:
        c.set_ui(p, 0)
    await us(width)
    for p in pins:
        c.set_ui(p, 1)


async def send(c, bits, width, gap):
    """one card, then 1.3 ms of quiet"""
    for b in bits:
        await pulse(c, [b], width)
        await us(gap)
    await us(1300)


@cocotb.test()
async def both_roles(dut):
    """chip sends at its fastest legal rate while it hears a slower reader"""
    cards = [(0xFF, 0xFFFE), (0x5A, 0x1C37)]
    c = await fresh(dut)
    await start_all(c, "wiegand_tx", "wiegand_rx", PULSE=3000, SPACE=12030, QUIET=200)
    zeros, ones = trace_uo(c, 0), trace_uo(c, 1)
    await us(5)
    await c.push(0, [w for pair in cards for w in pair])
    await send(c, to_bits(0x01, 0x7FFE), 100, 700)
    assert await collect(c, 1, 2) == [0x01, 0x7FFE]
    pulses = sorted([(*p, 0) for p in zeros.pulses(0)] + [(*p, 1) for p in ones.pulses(0)])
    assert len(pulses) == 52
    for i, (a, b) in enumerate(zip(pulses, pulses[1:])):
        assert 20 <= a[1] <= 100
        gap = b[0] - a[0] - a[1]
        assert 200 <= gap <= 20000 if i != 25 else gap >= 3000
    got = [p[2] for p in pulses]
    assert [got[:26], got[26:]] == [to_bits(*card) for card in cards]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def errors(dut):
    """shortest pulses and gaps, with 1 ms of quiet between cards"""
    c = await fresh(dut)
    await c.run("wiegand_rx", QUIET=200)
    card = to_bits(0xC3, 0x8001)
    await send(c, card, 20, 200)
    await pulse(c, [0], 3)                                  # noise
    await us(100)
    await send(c, [1 - card[0]] + card[1:], 20, 200)        # wrong even parity
    await send(c, card[:-1] + [1 - card[-1]], 20, 200)      # wrong odd parity
    await send(c, card[:9], 20, 200)                        # cable pulled out
    await send(c, card + [0], 20, 200)
    await pulse(c, [0, 1], 50)                              # both wires low
    await us(1300)
    await send(c, card, 20, 200)
    want = [0xC3, 0x8001, 0x100, 0x100, 0x200, 0x200, 0x200, 0xC3, 0x8001]
    assert await collect(c, 1, len(want)) == want
    assert (await c.status())["late"] == 0
