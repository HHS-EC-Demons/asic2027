# SPDX-License-Identifier: Apache-2.0
"""examples of docs/assembler.md, read from this page, so each one assembles and does what our page says"""

import os
import random
import re

import cocotb

from chip import MHZ, ROOT, asm, fresh
from pulse import us


def read(*path):
    with open(os.path.join(ROOT, *path)) as f:
        return f.read()


FIRST, TEST, GUESS, *_ = re.findall(r"^```\n(.*?)^```", read("docs", "assembler.md"), re.S | re.M)


@cocotb.test()
async def first_program(dut):
    assert read("programs", "uart_rx.s").endswith(FIRST)


@cocotb.test()
async def first_test(dut):
    names = {}
    exec(TEST.replace("@cocotb.test()\n", ""), names)
    await names["letter"](dut)


@cocotb.test()
@cocotb.parametrize(clocks=[65, 130, 260, 521])
async def first_guess(dut, clocks):
    c, r = await fresh(dut), random.Random(clocks)
    await c.load(asm.assemble(GUESS))
    await c.go(0)
    bit, sent, got = clocks / MHZ * r.uniform(0.985, 1.015), [], []
    while len(got) < 8:
        sent.append(r.randrange(256))
        assert len(sent) < 40, "no copy is left"
        for level in [0] + [sent[-1] >> i & 1 for i in range(8)] + [1]:
            c.set_ui(0, level)
            await us(bit)
        await us(r.choice([0, bit, 5 * bit]))
        got += [v for v in await c.pull(1, 2) if v is not None]
    assert got == [word for byte in sent[-4:] for word in (clocks, byte)]
