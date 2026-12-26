# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import manch
from bits import to_bits, to_bytes
from chip import fresh, program

TEXT = [list(b"Manchester"), [0x00, 0xFF, 0x55, 0xAA, 0xD5], [0x7F]]


async def begin(dut, entry, idle=0, **defs):
    c = await fresh(dut)
    c.set_ui(0, idle)
    prog = program("manch", **defs)
    await c.load(prog)
    await c.go(prog.labels[entry])
    return c


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(half=[6, 30, 77, 600], kind=["plain", "swapped", "differential"])
async def sends(dut, half, kind):
    diff = kind == "differential"
    c = await begin(dut, "dsend" if diff else "send", HALF=half, FLIP=4 * (kind == "swapped"))
    rate = 0.5e12 / (half * 16666)
    for text in TEXT[:2] if half == 600 else TEXT:
        log = cocotb.start_soon(manch.record(c, rate, 2))
        await c.push(0, text[:-1] + [text[-1] | 0x100])
        levels = await log
        if kind == "swapped":
            levels = [1 - v for v in levels]
        bits = manch.inside(levels, diff)
        head = [0xFF, 0xFF, 0xFF, 0x7F] if diff else [0x55] * 4 + [0xD5]
        assert to_bytes(bits) == head + text
        await Timer(round(10e12 / rate), "ps")
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(rate=[1e6, 250e3, 50e3], error=[-0.1, 0, 0.1], kind=["plain", "swapped", "differential"])
async def finds_and_hears(dut, rate, error, kind):
    diff = kind == "differential"
    swap = int(kind == "swapped")
    c = await begin(dut, "dhear" if diff else "hear", idle=swap)
    seen = [round(60e6 / rate) + swap]
    at = swap
    for text in TEXT[1:] if rate < 100e3 else TEXT:
        if diff:
            levels = manch.halves([1] * 20 + [0] + to_bits(text), True, at)
            rest = levels[-1]
        else:
            levels = [v ^ swap for v in manch.halves(to_bits([0x55] * 3 + [0xD5] + text), False)]
            rest = swap
        await manch.send(lambda v: c.set_ui(0, v), levels, rate * (1 + error), at, rest, 0.05)
        at = rest
        assert await c.drain(1, len(text) + 2, 300) == seen + text + [0x100]
    s = await c.status()
    assert bin(s["alive"]).count("1") == 1 and s["late"] == 0
