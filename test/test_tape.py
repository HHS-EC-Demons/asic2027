# SPDX-License-Identifier: Apache-2.0

import cocotb

import uart
from chip import fresh


def lasted(word):
    """clocks a level lasted before this change"""
    return (word & 0x7FF) << (6 if word & 0x800 else 0)


@cocotb.test()
async def trace_for_host(dut):
    c = await fresh(dut)
    await c.run("trace")
    waits = [7, 1, 2, 300, 2047, 5000, 90000, 3]
    lv = 0xF
    want = []
    for i, n in enumerate(waits):
        lv ^= 1 << (i % 4)
        c.set_ui(i % 4, (lv >> (i % 4)) & 1)
        want.append(lv)
        await c.cycles(n)
    await c.cycles(20)
    got = await c.read(0x201, len(waits))
    assert [w >> 12 for w in got] == want
    for w, n in zip(got[1:], waits):
        assert n - 64 < lasted(w) <= n if n > 2047 else lasted(w) == n
    assert (await c.tape()) == {"head": len(waits) + 1, "ok": 1, "live": 1, "lost": 0}


@cocotb.test()
@cocotb.parametrize(baud=[115200, 921600], flip=[0, 1])
async def uart_late_guess(dut, baud, flip):
    c = await fresh(dut)
    c.set_ui(0, 1 ^ flip)
    await c.run("uart_late")
    data = list(b"hello late chip")
    await uart.send(lambda v: c.set_ui(0, v ^ flip), data, baud)
    got = await c.drain(1, len(data) + 2)
    assert got[0] == flip and got[1] == {115200: 260, 921600: 32}[baud]
    assert got[2:] == data
    s = await c.status()
    assert bin(s["alive"]).count("1") == 2 and s["late"] == 0
    assert (await c.tape())["live"] == 1
