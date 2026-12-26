# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import leds
from chip import fresh
from pulse import collect, trace_uo, us


@cocotb.test()
@cocotb.parametrize((("kind", "size", "high"), [("ws2812b", 3, 24), ("sk6812", 4, 18)]))
async def strip(dut, kind, size, high):
    # two frames of 60 leds, then an odd number of bytes
    rnd = random.Random(size)
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("ws2812_tx", ZERO=high, ONE=2 * high)
    out = trace_uo(c, 0)
    frames = [[rnd.randrange(256) for _ in range(60 * size)], [0xFF, 0x00] * 30 * size, [0xA5] * 9]
    for f in frames:
        pairs = f + [0]
        await c.write(0, [pairs[i] << 8 | pairs[i + 1] for i in range(0, len(f), 2)])
        await c.push(0, [len(f)])
        assert await collect(c, 1, 1) == [0]
    assert [leds.to_bytes(f) for f in leds.decode(out, kind)] == frames
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize((("high", "low"), [(0, 0), (-0.15, -0.15), (0.15, 0.15), (-0.15, 0.15)]))
async def receive(dut, high, low):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("ws2812_rx")
    put = lambda v: c.set_ui(0, v)
    data = [0x00, 0xFF, 0xA5, 0x01, 0x80, 0x7E] * 4
    got = cocotb.start_soon(collect(c, 1, 2 * len(data) + 2, every=5))
    for _ in range(2):
        await leds.send(put, leds.to_bits(data), high=high, low=low)
    assert await got == (data + [0x8000 + len(data)]) * 2
    # a frame cut inside its second byte gives one byte, and next frame is whole
    await leds.send(put, leds.to_bits([0x3C, 0xFF])[:13], high=high, low=low)
    await leds.send(put, leds.to_bits(data[:3]), high=high, low=low)
    assert await collect(c, 1, 6) == [0x3C, 0x8001] + data[:3] + [0x8003]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def one_led(dut):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("ws2812_pixel")
    await us(5)
    out = trace_uo(c, 1)
    put = lambda v: c.set_ui(0, v)
    first, rest = [0x12, 0x34, 0x56], [0xFF, 0x00, 0xA5, 0x81, 0x7E, 0x18]
    for _ in range(2):
        await leds.send(put, leds.to_bits(first + rest))
        assert await collect(c, 1, 2) == [0x12, 0x3456]
    await leds.send(put, leds.to_bits(first))
    assert await collect(c, 1, 2) == [0x12, 0x3456]
    assert [leds.to_bytes(f) for f in leds.decode(out, "ws2812b")] == [rest, rest]
    assert (await c.status())["late"] == 0
