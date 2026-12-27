# SPDX-License-Identifier: Apache-2.0
"""international morse code of itu-r m.1677-1, a dash is 3 dots, gaps are 1, 3 and 7 dots"""

import random

import cocotb

from chip import fresh
from pulse import now, start_all, trace_uo, us

SIGNALS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890.,:?'-/()\"=+@", """
    .- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..
    .---- ..--- ...-- ....- ..... -.... --... ---.. ----. -----
    .-.-.- --..-- ---... ..--.. .----. -....- -..-. -.--. -.--.- .-..-. -...- .-.-. .--.-.""".split(), strict=True))
TEXT = "THE QUICK BROWN FOX JUMPS OVER LAZY DOGS 12345 67890 .,:?'-/()\"=+@ "


def dots(signals):
    """on and off times by turns, for signals of letters in words"""
    out = []
    for word in signals:
        for letter in word:
            for s in letter:
                out += [3 if s == "-" else 1, 1]
            out[-1] = 3
        out[-1] = 7
    return out


def spell(text):
    return [[SIGNALS[v] for v in word] for word in text.split()]


async def key(c, pin, signals, dot, wobble=0.0):
    r = random.Random(3)
    for i, n in enumerate(dots(signals)):
        c.set_ui(pin, 1 - i % 2)
        await us(n * dot * r.uniform(1 - wobble, 1 + wobble))


async def talk(c, text, want):
    """feed a sender and empty receivers by turns, until each queue gave what it should"""
    left, got = list(text.encode()), {q: [] for q in want}
    end = now() + 40000
    while left or any(len(got[q]) < len(want[q]) for q in want):
        if left and (await c.status())["queues"] >> 8 & 1:
            await c.push(0, [left.pop(0)])
        for q in want:
            got[q] += [v for v in await c.pull(q, 2) if v is not None]
        assert now() < end, f"left {left}, got {got}"
        await us(50)
    assert got == want


async def begin(dut, *names, **defs):
    c = await fresh(dut)
    c.set_ui(0, 0)
    c.set_ui(1, 0)
    await start_all(c, *names, **defs)
    return c, trace_uo(c, 0)


@cocotb.test()
async def both_ways(dut):
    """a dot of 25 us, while others send with 20 and 40 us"""
    c, out = await begin(dut, "morse_tx", "morse_rx", ("morse_rx", {"ui0": "ui1", 1: 3, 2: 4}), TICK=300, UNIT=5)
    fast, slow = TEXT[:41], TEXT[41:]
    cocotb.start_soon(key(c, 0, spell(fast), 20, 0.1))
    cocotb.start_soon(key(c, 1, spell(slow), 40, 0.1))
    await talk(c, TEXT[:-1].lower(), {1: list(fast.encode()), 3: list(slow.encode())})
    want = dots(spell(TEXT))
    while len(out.edges) <= len(want):
        await us(100)
    got = [b[0] - a[0] for a, b in zip(out.edges[1:], out.edges[2:])]
    for i, (a, b) in enumerate(zip(got, want[:-1], strict=True)):
        assert abs(a - 25 * b) < (1.5 if i % 2 else 0.1), f"time {i} is {a:.1f} us, wanted {25 * b}"
    assert (await c.status())["late"] == 0


@cocotb.test()
async def odd_signals(dut):
    """no letter has these signals, and a sender changes its speed little by little"""
    c, _ = await begin(dut, "morse_rx", TICK=300, UNIT=5)
    cocotb.start_soon(key(c, 0, [[".-.-", "........", "-.-"]], 25))
    await talk(c, "", {1: [0x801A, 0x8100, ord("K"), 32]})
    for dot in (30, 37, 46, 37, 30, 24, 19):
        cocotb.start_soon(key(c, 0, spell("PQ"), dot))
        await talk(c, "", {1: list(b"PQ ")})
        await us(3 * dot)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def real_ticks(dut):
    """ticks of 1 ms, but only 2 in a dot"""
    c, out = await begin(dut, "morse_tx", UNIT=2)
    await c.push(0, list(b"a"))
    await us(11500)
    got = [b[0] - a[0] for a, b in zip(out.edges[1:], out.edges[2:])]
    assert all(abs(a - b) < 1 for a, b in zip(got, [2000, 2000, 6000], strict=True)), got
    assert (await c.status())["late"] == 0
