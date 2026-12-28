# SPDX-License-Identifier: Apache-2.0
"""families which guess without end take turns, and a host still starts a thread beside these"""

import cocotb

from chip import Chip, asm

GUESS = """
listen: wire in=ui0
        pull z, 0               # a number for this family
        mov  h, guess
guess:  add  p, 1
        st   p, [z]             # how often this family has guessed
        fork {n}
        do 1 {{ now: is0 }}       # wrong for every copy, as ui0 is high
        halt
new:    mov  x, 7
        st   x, [15]
        halt
"""


async def guessing(dut, n, families):
    c = Chip(dut)
    await c.start()
    prog = asm.assemble(GUESS.format(n=n))
    await c.load(prog)
    await c.write(0, [0] * 16)
    await c.push(0, list(range(families)))
    for _ in range(families):
        await c.frame(6, words=[prog.labels["listen"]])
    return c, prog


@cocotb.test()
async def turns(dut):
    """no family starves while others fork"""
    for n, families in (2, 6), (2, 7), (4, 3), (2, 3):
        c, _ = await guessing(dut, n, families)
        old = await c.read(0, families)
        await c.cycles(4000)
        counts = [b - a for a, b in zip(old, await c.read(0, families))]
        print(f"FAIR {families} families of {n} copies forked {counts} times")
        assert min(counts) > 20 and max(counts) <= 3 * min(counts)


@cocotb.test()
async def starts(dut):
    """a host starts a thread while families fork at every chance"""
    for families in range(1, 8):
        c, prog = await guessing(dut, 2, families)
        await c.cycles(100)
        await c.frame(6, words=[prog.labels["new"]])
        await c.cycles(60)
        assert await c.read(15) == [7], f"no thread beside {families} families"
