# SPDX-License-Identifier: Apache-2.0
"""serial infrared with pulse limits from irda physical layer 1.x"""

import random

import cocotb
from cocotb.triggers import Timer

from chip import CLK_PS, fresh
from line import Line

# baud, longest pulse in us, shortest is always 1.41
LONGEST = {9600: 22.13, 115200: 2.23}
SHORTEST = 1.41


async def shine(c, data, baud, width_us, jitter=0.0, seed=1):
    """light pulses for each zero, detector output falls during light"""
    bit = 1e12 / baud
    r = random.Random(seed)
    now = 0
    for i, v in enumerate(data):
        frame = [0] + [(v >> k) & 1 for k in range(8)] + [1]
        for k, b in enumerate(frame):
            if b:
                continue
            at = max(now, round((10 * i + k + r.uniform(0, jitter)) * bit))
            if at > now:
                await Timer(at - now, "ps")
            c.set_ui(0, 0)
            await Timer(round(width_us * 1e6), "ps")
            c.set_ui(0, 1)
            now = at + round(width_us * 1e6)
    await Timer(round(10 * len(data) * bit) - now, "ps")


def seen(line, baud):
    """bytes and pulse widths in us on a led line"""
    bit = 1e12 / baud
    out, widths = [], []
    t0 = line.after(0, 1)
    while t0 is not None:
        v, t = 0x3FF, t0
        while t is not None and t < t0 + 9.5 * bit:
            k = round((t - t0) / bit)
            assert abs((t - t0) / bit - k) < 0.02
            v &= ~(1 << k)
            widths.append((line.after(t, 0) - t) / 1e6)
            t = line.after(t, 1)
        assert v >> 9 == 1 and v & 1 == 0
        out.append(v >> 1 & 255)
        t0 = t
    return out, widths


@cocotb.test()
@cocotb.parametrize(baud=[9600, 115200])
async def sends_light(dut, baud):
    c = await fresh(dut)
    await c.run("irda", BIT=round(1e12 / baud / CLK_PS))
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    data = [0x00, 0xFF, 0x53] if baud < 1e5 else [0x00, 0xFF, 0x55, 0xAA, 0x81, 0x7E]
    await c.push(0, data)
    await Timer(round((10 * len(data) + 2) * 1e12 / baud), "ps")
    got, widths = seen(line, baud)
    assert got == data
    assert SHORTEST <= min(widths) and max(widths) <= LONGEST[baud]
    assert c.uo(0) == 0
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(baud=[9600, 115200], short=[0, 1], off=[-0.02, 0.02])
async def hears_light(dut, baud, short, off):
    c = await fresh(dut)
    await c.run("irda", BIT=round(1e12 / baud / CLK_PS))
    data = [0x00, 0xA5] if baud < 1e5 else [0x00, 0xFF, 0x55, 0xAA, 0x81, 0x7E]
    await shine(c, data, baud * (1 + off), SHORTEST if short else LONGEST[baud], 0.05)
    assert await c.drain(1, len(data)) == data
    assert (await c.status())["late"] == 0


@cocotb.test()
async def ignores_flicker(dut):
    c = await fresh(dut)
    await c.run("irda")
    for ns in (100, 300, 600):
        c.set_ui(0, 0)
        await Timer(ns, "ns")
        c.set_ui(0, 1)
        await Timer(20, "us")
    await shine(c, [0x42], 115200, 1.6)
    for _ in range(10):             # light even in a stop bit, so no byte
        c.set_ui(0, 0)
        await Timer(1600, "ns")
        c.set_ui(0, 1)
        await Timer(7081, "ns")
    await Timer(100, "us")
    await shine(c, [0x43], 115200, 1.6)
    assert await c.pull(1, 3) == [0x42, 0x43, None]
