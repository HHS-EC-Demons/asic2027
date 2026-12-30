# SPDX-License-Identifier: Apache-2.0
"""DShot between a flight controller and motor drivers, with each partner written from public descriptions"""

import random

import cocotb

from chip import MHZ, fresh, program
from pulse import collect, now, trace_uo, us

RATES = 150, 300, 600, 1200     # kbit/s
HIGHS = (0.375, 0.75), (0.35, 0.7)      # parts of a bit a 0 and a 1 stay high, as published and as Betaflight sends


def word(value, check=0):
    """12 bits and their check, which is all three nibbles XORed, or its inverse if check is 15"""
    return value << 4 | (value ^ value >> 4 ^ value >> 8 ^ check) & 15


def read(widths, bit):
    """bits a motor driver gets from pulses of these lengths"""
    bits = 0
    for w in widths:
        fits = [b for b, high in enumerate(HIGHS[0]) if abs(w / bit - high) < 0.03]
        assert len(fits) == 1, f"a pulse of {w / bit:.3f} bits"
        bits = bits << 1 | fits[0]
    return bits


@cocotb.test()
@cocotb.parametrize(rate=RATES)
async def sender(dut, rate):
    c = await fresh(dut)
    await c.run("dshot_tx", BIT=MHZ * 1000 // rate)
    out, r, bit = trace_uo(c, 0), random.Random(rate), 1000 / rate
    values = [0, 0xFFF, 1046 << 1] + [r.randrange(4096) for _ in range(7)]
    await c.push(0, values)
    await us(20 * bit * len(values))
    pulses = out.pulses(1)
    assert len(pulses) == 16 * len(values)
    for i, value in enumerate(values):
        frame = pulses[16 * i:16 * i + 17]
        starts = [t for t, _ in frame]
        steps = [(b - a) / bit for a, b in zip(starts, starts[1:])]
        assert all(abs(s - 1) < 0.01 for s in steps[:15]) and min(steps[15:], default=9) > 3
        for clock in 0.99, 1.01:
            assert read([w for _, w in frame[:16]], bit * clock) == word(value)
    assert word(1046 << 1) == 0b1000001011000110        # an example of brushlesswhoop.com
    assert (await c.status())["late"] == 0


async def send(put, bits, bit, highs, count=16):
    for i in range(15, 15 - count, -1):
        high = bit * highs[bits >> i & 1]
        put(1)
        await us(high)
        put(0)
        await us(bit - high)


@cocotb.test()
@cocotb.parametrize(rate=RATES)
async def receiver_names_each_wire(dut, rate):
    """our chip listens before a first frame, which counts too"""
    c = await fresh(dut)
    r = random.Random(rate)
    await c.load(program("dshot_rx"))
    for wire in range(4):
        for i in range(4):
            c.set_ui(i, i != wire and r.randrange(2))
        await c.go(0)
        bit, highs = r.uniform(0.99, 1.01) * 1000 / rate, r.choice(HIGHS)
        values = [r.randrange(4096) for _ in range(4)]
        await us(r.uniform(2, 60))
        for v in values:
            await send(lambda level: c.set_ui(wire, level), word(v), bit, highs)
            await us(r.uniform(2, 9) * bit)
        assert await collect(c, 1, 6, every=20) == [wire, rate] + values
        await c.stop()


async def noise(put, r, kind):
    """what else a wire may carry"""
    while True:
        if kind == "pulses":
            for level in 1, 0:
                put(level)
                await us(r.uniform(0.1, 5))
        elif kind == "letters":         # 1 Mbaud
            for level in [0] + [r.randrange(2) for _ in range(8)] + [1]:
                put(level)
                await us(1)
            await us(r.uniform(0, 10))
        elif kind == "clock":           # 400 kHz
            for level in 0, 1:
                put(level)
                await us(1.25)
        elif kind == "hurry":           # one bit of DShot600, then shorter ones
            for i in range(20):
                await send(put, r.choice([0, 0x8000]), 1.2 if i else 1000 / 600, HIGHS[0], 1)
            await us(5)
        else:                           # colours of an LED, 800 kbit/s
            for _ in range(24):
                high = r.choice([0.4, 0.8])
                put(1)
                await us(high)
                put(0)
                await us(1.25 - high)
            await us(r.uniform(5, 15))


@cocotb.test()
@cocotb.parametrize(rate=RATES, others=[("low", "high", "low"), ("pulses",) * 3, ("letters", "clock", "colours")])
async def receiver_joins_late(dut, rate, others):
    """our chip starts inside of a frame, some checks are wrong and some frames cut short"""
    c = await fresh(dut)
    r = random.Random(f"{rate} {others}")
    wire, *free = r.sample(range(4), 4)
    for i, kind in zip(free, others):
        c.set_ui(i, kind == "high")
        if kind not in ("low", "high"):
            cocotb.start_soon(noise(lambda level, i=i: c.set_ui(i, level), random.Random(i), kind))
    bit, highs = r.uniform(0.99, 1.01) * 1000 / rate, r.choice(HIGHS)
    log, last = [], []

    async def pilot():
        while not last or len(log) < last[0]:
            value, kind = r.randrange(4096), r.choice(["right", "right", "wrong", "short"])
            log.append((now(), value, kind))
            await send(lambda level: c.set_ui(wire, level), word(value, kind == "wrong" and r.randrange(1, 16)),
                       bit, highs, r.randrange(1, 16) if kind == "short" else 16)
            await us(max(2, 2 * bit) + r.choice([0, r.uniform(0, 20)]) * bit)

    task = cocotb.start_soon(pilot())
    await us(r.uniform(1, 200))
    await c.run("dshot_rx")
    ready = now()
    last.append(len(log) + 10)
    await task
    await us(20)
    name, got = await c.pull(1, 2), [v for v in await c.pull(1, 13) if v is not None]
    assert name == [wire, rate]
    right = [(t, v) for t, v, kind in log if kind == "right"]
    assert len(got) >= sum(t > ready for t, _ in right), "a whole frame got lost"
    assert got == [v for _, v in right][-len(got):]


@cocotb.test()
async def receiver_names_no_noise(dut):
    c = await fresh(dut)
    for i, kind in enumerate(["pulses", "hurry", "letters", "hurry"]):
        cocotb.start_soon(noise(lambda level, i=i: c.set_ui(i, level), random.Random(i), kind))
    await c.run("dshot_rx")
    await us(2500)
    assert await c.pull(1) == [None]
