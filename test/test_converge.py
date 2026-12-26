# SPDX-License-Identifier: Apache-2.0
"""how many bits of an unknown uart pass before one guess is left, printed for docs"""

import random

import cocotb
from cocotb.triggers import RisingEdge

import uart
from chip import fresh

RATES = [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600]
KINDS = {
    "random": lambda rng: rng.randrange(256),
    "text": lambda rng: rng.choice(b"the quick brown fox jumps over 13 lazy dogs"),
}


@cocotb.test()
@cocotb.parametrize(kind=list(KINDS), baud=RATES[:6])
async def bits_to_answer(dut, kind, baud):
    c = await fresh(dut)
    await c.run("uart_guess")
    clocks = 60e6 / baud
    took = []
    for seed in range(5):
        rng = random.Random(seed)
        data = [KINDS[kind](rng) for _ in range(6)]
        assert (await c.status())["alive"] == 0xFF
        task = cocotb.start_soon(uart.send(lambda v: c.set_ui(0, v), data, baud))
        n = 0
        while not int(dut.user_project.u_core.solo.value) & int(dut.user_project.u_core.alive.value):
            await RisingEdge(dut.clk)
            n += 1
            assert n < 60 * clocks, "still more than one guess after 6 bytes"
        took.append(n / clocks)
        await task
        assert await c.drain(1, len(data) + 1) == [round(clocks) // 2] + data
        await c.stop()
        await c.go(0)
    cocotb.log.info(f"answer {kind} {baud} after " + " ".join(f"{t:.1f}" for t in sorted(took)) + " bits")
