# SPDX-License-Identifier: Apache-2.0
"""each program of test_together with its partner, while all other slots compute and a host reads without rest

slots take turns, so a program which holds its rate here also holds this rate beside others, as long as these do not fork"""

import cocotb
from cocotb.triggers import Timer

from board import UI, Board, now
from chip import asm, fresh
from pulse import start_all
from test_together import PROGRAMS, Talks, share

TALKS = {
    "uart_tx": "uart_out", "uart_rx": "uart_in", "spi_ctrl": "spi", "i2c_regs": "i2c", "ps2_device": "ps2",
    "swd_target": "swd", "jtag_tap": "jtag", "ws2812_tx": "strip", "quadrature": "knob",
}


@cocotb.test()
@cocotb.parametrize(name=list(TALKS))
async def beside_busy_threads(dut, name):
    c = await fresh(dut)
    share(c)
    b = Board(c)
    for w, v in {UI: 0, UI + 1: 0, UI + 2: 1, UI + 3: 0, UI + 4: 1, 4: 1, 6: 1, 7: 1}.items():
        b.drive(w, v, "rest")
    cocotb.start_soon(b.run())
    await Timer(1, "us")
    await c.write(100, [0] * 8)             # finished gates start with unknown bits
    at = await start_all(c, next(p for p in PROGRAMS if p[0] == name))
    await Timer(20, "us")
    own = bin((await c.status())["alive"]).count("1")
    await c.load(asm.assemble("spin: jmp spin", "spin", first=at), at)
    for _ in range(asm.SLOTS - own):
        await c.go(at)
    assert (await c.status())["alive"] == (1 << asm.SLOTS) - 1

    for w in range(32):
        b.held[w].pop("rest", None)
    for w, who in {UI: "motor", UI + 1: "motor", UI + 3: "spi"}.items():
        b.drive(w, 0, who)
    b.drive(UI + 2, 1, "uart")
    t = Talks(c, b, now() + 1_000_000_000)

    async def reads():
        while t.more():
            await c.read(100, 8)
    host = cocotb.start_soon(reads())
    await getattr(t, TALKS[name])()
    await host
    s = await c.status()
    print(f"BUSY {name} on {own} slots beside {asm.SLOTS - own} busy ones, " + ", ".join(f"{n} {k}" for k, n in t.count.items()))
    assert s["late"] == 0 and not b.clashes, (s, b.clashes[:3])
