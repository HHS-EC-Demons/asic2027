# SPDX-License-Identifier: Apache-2.0
"""dmx512 with timing limits from ansi e1.11"""

import random

import cocotb
from cocotb.triggers import Timer

import uart
from chip import fresh
from line import Line


async def us(n):
    await Timer(round(n * 1e6), "ps")


async def packet(c, slots, code=0, low=92, high=12, bit_us=4.0, gap=0):
    """a console, break and mark lengths in us"""
    c.set_ui(0, 0)
    await us(low)
    c.set_ui(0, 1)
    await us(high)
    for v in [code] + slots:
        await uart.send_any(lambda x: c.set_ui(0, x), [v], 1e6 / bit_us, stop=2)
        if gap:
            await us(gap)


async def heard(c):
    """packet count, slots in last one and first slots kept"""
    n, count = (await c.read(126, 2))
    return count, n, await c.read(0, 4)


@cocotb.test()
async def sender(dut):
    c = await fresh(dut)
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    await c.run("dmx_tx")
    rnd = random.Random(3)
    slots = [0, 255, 0x55] + [rnd.randint(0, 255) for _ in range(27)]
    for _ in range(2):
        await uart.feed(c, 0, [0x100] + slots)
    await us(800)
    t = 0
    for _ in range(2):
        fall = line.after(t, 0)
        rise = line.after(fall, 1)
        start = line.after(rise, 0)
        assert 92 <= (rise - fall) / 1e6 <= 1e6 and (start - rise) / 1e6 >= 12
        got = uart.decode(line, 250000, stop=2, start=rise)[:31]
        assert [f["data"] for f in got] == [0] + slots
        assert all(f["stop"] for f in got)
        assert max(f["error"] for f in got) < 0.02 * 10
        assert all(f["spare"] >= -0.01 for f in got[:-1])
        t = got[-1]["at"] + 43e6
        assert (t - fall) / 1e6 >= 1196
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(bit_us=[3.92, 4.0, 4.08])
async def receiver_limits(dut, bit_us):
    c = await fresh(dut)
    await c.run("dmx_rx", FIRST=3, COUNT=4)
    a = [9, 8, 0, 255, 0x55, 0xAA, 7, 6]
    b = [1, 2, 3, 4, 5, 6]
    await packet(c, a, low=88, high=8, bit_us=bit_us)
    await packet(c, b, low=176, high=100, bit_us=bit_us, gap=30)
    assert await heard(c) == (1, 8, [3, 4, 5, 6])
    assert (await c.status())["irq"] == 1
    await packet(c, a, bit_us=bit_us)
    await packet(c, [1] * 8, code=0xCC, bit_us=bit_us)      # not for dimmers
    await packet(c, [])
    assert await heard(c) == (3, 8, a[2:6])
    assert (await c.status())["late"] == 0


@cocotb.test()
async def receiver_errors(dut):
    c = await fresh(dut)
    await c.run("dmx_rx", FIRST=1, COUNT=4)
    await packet(c, [1, 2])
    await uart.send_any(lambda x: c.set_ui(0, x), [0x33], 250000, stop=2, flaw="stop")
    await us(20)
    await packet(c, [5, 6, 7])          # so packet before it does not count
    c.set_ui(0, 0)                      # low too long for a slot, too short for a break
    await us(70)
    c.set_ui(0, 1)
    await us(20)
    await packet(c, [8, 9, 10, 11])
    await packet(c, [])
    assert await heard(c) == (1, 4, [8, 9, 10, 11])


@cocotb.test()
async def receiver_full_universe(dut):
    c = await fresh(dut)
    await c.run("dmx_rx", FIRST=509, COUNT=4)
    await packet(c, [i & 255 for i in range(1, 513)])
    await packet(c, [])
    assert await heard(c) == (1, 512, [0xFD, 0xFE, 0xFF, 0x00])
    assert (await c.status())["late"] == 0
