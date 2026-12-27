# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh
from pulse import collect, now, start_all, trace_uo, us

# 12.34 mm, minus half an inch, then all zeros and all ones
READINGS = [1234, 1 << 23 | 1 << 20 | 1000, 0, 0xFFFFFF]


def words(readings):
    return [w for v in readings for w in (v & 0xFFFF, v >> 16)]


async def caliper(c, v, bit, n=24):
    """outside caliper, low bit first, data moves as its clock falls"""
    for i in range(n):
        c.set_ui(1, v >> i & 1)
        c.set_ui(0, 0)
        await us(bit / 2)
        c.set_ui(0, 1)
        await us(bit / 2)


def packets(clock, data):
    """readings of 24 bits, data has to rest around each rise of its clock"""
    at = lambda t: [v for since, v in data.edges if since <= t][-1]
    out, last = [], -1000
    for start, low in clock.pulses(0):
        rise = start + low
        assert at(rise - 20) == at(rise) == at(rise + 20)
        if rise - last > 1000:
            out.append([])
        out[-1].append(at(rise))
        last = rise
    assert all(len(p) == 24 for p in out)
    return [sum(b << i for i, b in enumerate(p)) for p in out]


@cocotb.test()
async def both_roles(dut):
    """chip shows four readings, last one twice, while it reads an outside caliper"""
    c = await fresh(dut)
    await start_all(c, "caliper_tx", "caliper_rx", REST=1)
    clock, data = trace_uo(c, 0), trace_uo(c, 1)
    start = now()

    async def show():
        for i, v in enumerate(READINGS):
            await us(start + 5600 * i - now())
            await c.push(0, words([v]))

    job = cocotb.start_soon(show())
    for v, bit in zip(READINGS, (175, 120, 250, 175)):
        await caliper(c, v, bit)
        await us(1200)
    await job
    assert await collect(c, 1, 8) == words(READINGS)
    await us(start + 5600 * 5 + 50 - now())
    assert packets(clock, data) == READINGS + READINGS[-1:]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def broken_packets(dut):
    """a reader which starts inside a packet, and a cable pulled out for a while"""
    c = await fresh(dut)
    c.set_ui(1, 1)
    await c.run("caliper_rx")
    await caliper(c, 0x155, 175, 9)
    await us(1100)
    await caliper(c, READINGS[1], 175)
    await us(1100)
    await caliper(c, 0xFFFFFF, 175, 23)
    await us(1100)
    await caliper(c, READINGS[0], 175)
    assert await collect(c, 1, 4) == words([READINGS[1], READINGS[0]])
    await us(1100)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0
