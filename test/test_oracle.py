# SPDX-License-Identifier: Apache-2.0
"""a chip that guessed must act like one told its answer, from its winning clock on"""

import random

import cocotb
from cocotb.triggers import RisingEdge

import uart
from chip import GATES, asm, fresh

# sends each byte back one byte later, on edges timed from incoming bits
ECHO = """
.equ RATES 0
        wire in=ui0 ck=ui0 out=uo0
        mode lsb
        mov h, lost
        %s
        mov z, x
        ld p, [z+RATES]
        shr p, 1
        shr q, p, 1
        mov y, 0x55
loop:   do 1 { fall: d0 ; q: is0 }
        do 1 { p: is0 }
        mov io, y
        do 8 { p: get put ; p: issame }
        mov y, io
        do 1 { p: is1 d1 }
        jmp loop
lost:   halt
"""


def rivals(rng, bit, n):
    """right rate in a random place among rates at least 12 percent off"""
    out = [bit]
    while len(out) < n:
        b = rng.randrange(40, 3000)
        if not 0.88 < b / bit < 1.12:
            out.append(b)
    rng.shuffle(out)
    return out


async def run(dut, setup, rates, data, baud):
    c = await fresh(dut)
    await c.write(0, rates)
    await c.load(asm.assemble(ECHO % setup))
    await c.go()
    s = await c.status()
    assert s["late"] == 0
    pins, alive = [], []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            pins.append((int(dut.uo_out.value) & 1, int(dut.uio_oe.value)))
            alive.append(bin(int(dut.user_project.s_alive.value)).count("1"))

    task = cocotb.start_soon(watch())
    await uart.send(lambda v: c.set_ui(0, v), data, baud)
    await c.cycles(200)
    task.cancel()
    late = (await c.status())["late"]
    return pins, alive, late


@cocotb.test(skip=GATES)
@cocotb.parametrize(seed=range(12))
async def same_as_told(dut, seed):
    rng = random.Random(seed)
    baud = rng.choice([921600, 460800, 230400, 115200])
    bit = round(60e6 / baud)
    n = rng.choice([2, 5, 8, asm.SLOTS])
    rates = rivals(rng, bit, n)
    # a rival fails only on bits it samples, so slowest one sets how long to send
    size = 14 + 24 * max(rates) // (10 * bit)
    data = [rng.randrange(256) for _ in range(size)]
    told, _, late = await run(dut, "mov x, 0", [bit], data, baud)
    assert late == 0
    guessed, alive, _ = await run(dut, f"fork {n}", rates, data, baud)
    win = alive.index(1) if 1 in alive else len(alive)
    assert 0 not in alive, "right guess was removed"
    assert win < len(guessed) - 10 * bit, "answer came too late to compare"
    assert all(p == guessed[0] for p in guessed[:win]), "a pin moved before one guess was left"
    # two clocks for its last pending level to reach a pad
    assert guessed[win + 2:] == told[win + 2:]
    cocotb.log.info(f"seed {seed} {baud} baud, {n} guesses, answer after {win / bit:.1f} bits "
                    f"or {win / max(rates):.1f} bits of its slowest rival, same from there on")
