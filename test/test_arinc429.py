# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import arinc429
from arinc429 import word
from chip import fresh, program
from eth import watch

LOST = 0
WORDS = [word(0o205, 1, 0x4A5C3, 3), word(0o377, 3, 0x7FFFF, 3), word(0, 0, 0, 0), word(0o001, 2, 1, 1)]


def halves(bits):
    return [sum(b << i for i, b in enumerate(bits[:16])), sum(b << i for i, b in enumerate(bits[16:]))]


async def begin(dut, entry, kbit):
    c = await fresh(dut)
    c.set_ui(0, 0)
    c.set_ui(1, 0)
    prog = program("arinc429", HALF=round(30000 / kbit))
    await c.load(prog)
    await c.go(prog.labels[entry])
    return c


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(kbit=[100, 12.5])
async def sends(dut, kbit):
    c = await begin(dut, "send", kbit)
    words = WORDS if kbit == 100 else WORDS[:2]
    log = cocotb.start_soon(watch(c, round(len(words) * 40e9 / kbit) + 100_000_000))
    await Timer(5, "us")
    # program makes parity, whatever bit 32 holds
    for i, w in enumerate(words):
        lo, hi = halves(w)
        await c.push(0, [lo, hi ^ (i & 1) << 15])
    assert arinc429.hear(await log, 1e9 / kbit) == words
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize((("kbit", "error", "jitter"), [(100, -0.01, 0), (100, 0.01, 0), (100, -0.01, 0.02), (100, 0.01, 0.02),
                                                   (12.5, -0.01, 0.02), (12.5, 0.01, 0.02)]))
async def hears(dut, kbit, error, jitter):
    c = await begin(dut, "hear", kbit)
    bit = 1e9 / kbit * (1 + error)
    a, b = lambda v: c.set_ui(0, v), lambda v: c.set_ui(1, v)
    words = WORDS if kbit == 100 else WORDS[:1]
    for w in words:
        await arinc429.talk(a, b, w, bit, jitter * bit)
    assert await c.drain(1, 2 * len(words), 100) == [h for w in words for h in halves(w)]
    # bad parity, a bit short, a bit too many, both lines at once
    w = WORDS[0]
    await arinc429.talk(a, b, w[:-1] + [1 - w[-1]], bit)
    if kbit == 100:
        await arinc429.talk(a, b, w[:-1], bit)
        await arinc429.talk(a, b, w + [0], bit)
        a(1)
        b(1)
        await Timer(round(bit), "ps")
        a(0)
        b(0)
        await Timer(round(4 * bit), "ps")
    assert await c.pull(1) == [None]
    assert await c.read(LOST) == [4 if kbit == 100 else 1]
    await arinc429.talk(a, b, WORDS[3], bit)
    assert await c.drain(1, 2, 100) == halves(WORDS[3])
    assert (await c.status())["late"] == 0
