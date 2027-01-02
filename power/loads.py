# SPDX-License-Identifier: Apache-2.0
"""keeps a finished layout busy in one way while dump.v writes what its gates do"""

import os
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import chip
from chip import asm, program

LOAD, MHZ = os.environ["LOAD"], int(os.environ["MHZ"])
FROM, LONG = float(os.environ["FROM"]), float(os.environ["LONG"])       # ns
chip.CLK_PS = 1_000_000 // MHZ
BUSY = """
loop:   add x, 1
        xor y, x
        shl z, y, 3
        jmp loop
"""


@cocotb.test()
async def load(dut):
    c = await chip.fresh(dut)
    rnd = random.Random(LOAD)
    alive = 0
    if LOAD == "uart":
        await c.load(program("uart_any_tx", BIT=round(MHZ * 1e6 / 115200)))
        await c.push(0, [rnd.getrandbits(8) for _ in range(16)])
        await c.go(0)
        alive = 1
    elif LOAD == "threads":
        await c.load(asm.assemble(BUSY))
        for _ in range(14):
            await c.go(0)
        alive = 0x3FFF
    assert (await c.status())["alive"] == alive
    began = get_sim_time("ns")
    assert began < FROM, f"{LOAD} only ran after {began} ns"
    while LOAD == "uart" and get_sim_time("ns") + 1_400_000 < FROM + LONG:      # more bytes, long before a dump
        await Timer(1_000_000, "ns")
        await c.push(0, [rnd.getrandbits(8) for _ in range(11)])
    await Timer(round(FROM + LONG - get_sim_time("ns")) + 1000, "ns")
    assert (await c.status())["alive"] == alive
