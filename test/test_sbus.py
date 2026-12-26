# SPDX-License-Identifier: Apache-2.0
"""sbus frames, 100 kbaud 8e2 with inverted levels, 16 channels of 11 bits low bit first"""

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import uart
from chip import fresh
from line import Line


def pack(channels, flags=0, end=0):
    v = sum(ch << (11 * i) for i, ch in enumerate(channels))
    return [0x0F] + [(v >> (8 * i)) & 255 for i in range(22)] + [flags, end]


def unpack(frame):
    v = sum(b << (8 * i) for i, b in enumerate(frame[1:23]))
    return [(v >> (11 * i)) & 0x7FF for i in range(16)]


def sticks(seed):
    r = random.Random(seed)
    return [0, 0x7FF, 0x400, 1] + [r.randint(172, 1811) for _ in range(12)]


async def transmit(c, frame, off=0, flaw=None):
    await uart.send_any(lambda v: c.set_ui(0, 1 - v), frame, 1e5 * (1 + off), 8, "even", 2, flaw)


async def quiet(us):
    await Timer(us, "us")


async def state(c):
    v = await c.read(0, 18)
    return v[:16], v[16], v[17]


async def receiver(dut):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("sbus_rx")
    return c


@cocotb.test()
@cocotb.parametrize(off=[-0.02, 0.02])
async def hears_frames(dut, off):
    c = await receiver(dut)
    await quiet(200)
    for i in (1, 2):
        ch = sticks(i)
        await transmit(c, pack(ch, flags=4 * i + 1), off)
        await quiet(300)
        assert await state(c) == (ch, 4 * i + 1, i)
        assert (await c.status())["irq"] == 1
    assert (await c.status())["late"] == 0


@cocotb.test()
async def drops_bad_frames(dut):
    c = await receiver(dut)
    good = pack(sticks(5))
    await transmit(c, good[8:])                 # switched on inside a frame
    await quiet(300)
    ch = sticks(6)
    await transmit(c, pack(ch))
    await quiet(300)
    assert await state(c) == (ch, 0, 1)
    await transmit(c, good[:7])
    await transmit(c, good[7:8], flaw="parity")
    await transmit(c, good[8:])
    await quiet(300)
    await transmit(c, good[:11])                # cut short
    await quiet(300)
    await transmit(c, good[:24] + [0x55])       # wrong end
    await quiet(300)
    assert await state(c) == (ch, 0, 1)
    ch = sticks(7)
    await transmit(c, pack(ch, 8))
    await quiet(300)
    assert await state(c) == (ch, 8, 2)


@cocotb.test()
async def sends_frames(dut):
    c = await fresh(dut)
    ch = sticks(9)
    await c.write(0, ch + [3])
    line = Line(lambda: 1 - c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    begin = get_sim_time("ps")
    await c.run("sbus_tx")
    await quiet(3500)
    got = uart.decode(line, 1e5, 8, "even", 2, begin)
    assert [f["data"] for f in got] == pack(ch, 3)
    assert unpack([f["data"] for f in got]) == ch
    assert all(f["parity"] and f["stop"] for f in got)
    assert max(f["error"] for f in got) < 0.01
    assert max(f["spare"] for f in got[:-1]) < 0.5
    await c.write(0, sticks(10))
    await quiet(3800)
    more = uart.decode(line, 1e5, 8, "even", 2, begin)
    assert [f["data"] for f in more[25:27]] == pack(sticks(10))[:2]
    assert abs((more[25]["at"] - got[0]["at"]) / 1e9 - 7) < 0.02
    assert (await c.status())["late"] == 0
