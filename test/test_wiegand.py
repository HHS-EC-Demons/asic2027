# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh
from pulse import collect, trace_uo, us


def to_bits(facility, card):
    """even parity over first 12 bits, 24 bits, odd parity over last 12"""
    v = [(facility << 16 | card) >> i & 1 for i in reversed(range(24))]
    return [sum(v[:12]) % 2] + v + [1 - sum(v[12:]) % 2]


@cocotb.test()
async def reader(dut):
    """chip sends as a card reader at its fastest legal rate"""
    cards = [(0x00, 0x0000), (0xFF, 0xFFFE), (0x5A, 0x1C37)]
    c = await fresh(dut)
    await c.run("wiegand_tx", PULSE=3000, SPACE=12030)
    zeros, ones = trace_uo(c, 0), trace_uo(c, 1)
    await us(5)
    await c.push(0, [w for pair in cards for w in pair])
    for _ in range(3 * 11):
        await us(1000)
    pulses = sorted([(*p, 0) for p in zeros.pulses(0)] + [(*p, 1) for p in ones.pulses(0)])
    assert len(pulses) == 78
    for i, (a, b) in enumerate(zip(pulses, pulses[1:])):
        assert 20 <= a[1] <= 100
        gap = b[0] - a[0] - a[1]
        assert 200 <= gap <= 20000 if i % 26 != 25 else gap >= 3000
    got = [p[2] for p in pulses]
    assert [got[i:i + 26] for i in (0, 26, 52)] == [to_bits(*card) for card in cards]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize((("width", "gap"), [(20, 200), (100, 400)]))
async def controller(dut, width, gap):
    """chip listens to a reader, with 1 ms of quiet between cards"""
    c = await fresh(dut)
    await c.run("wiegand_rx", QUIET=200)

    async def pulse(pins, w):
        for p in pins:
            c.set_ui(p, 0)
        await us(w)
        for p in pins:
            c.set_ui(p, 1)

    async def send(bits):
        for b in bits:
            await pulse([b], width)
            await us(gap)
        await us(1300)

    card = to_bits(0xC3, 0x8001)
    await send(card)
    await pulse([0], 3)                                     # noise
    await us(100)
    await send(to_bits(0x01, 0x7FFE))
    await send([1 - card[0]] + card[1:])                    # wrong even parity
    assert await collect(c, 1, 5) == [0xC3, 0x8001, 0x01, 0x7FFE, 0x100]
    if width == 100:
        return
    await send(card[:-1] + [1 - card[-1]])                  # wrong odd parity
    await send(card[:9])                                    # cable pulled out
    await send(card + [0])
    await pulse([0, 1], 50)                                 # both wires low
    await us(1300)
    await send(card)
    assert await collect(c, 1, 6) == [0x100, 0x200, 0x200, 0x200, 0xC3, 0x8001]
    assert (await c.status())["late"] == 0
