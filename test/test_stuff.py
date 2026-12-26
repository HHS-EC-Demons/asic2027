# SPDX-License-Identifier: Apache-2.0
"""a burst that moves no bits ends, even when one before stopped with a stuffed bit due"""

import cocotb

from chip import asm, fresh

STOP = {
    "error": "do 8 { p: get }",             # a seventh one breaks stuffing
    "guard": "guard ui1 high\n do 8 { p: get }",
    "idle": "do 8 stream { p: get }\n pull x, 2\n idle\n jmp after",
}


@cocotb.test()
@cocotb.parametrize(how=list(STOP))
async def wait_after_six_ones(dut, how):
    c = await fresh(dut)
    c.set_ui(1, 0)
    await c.load(asm.assemble(f"""
        wire in=ui0
        mode stuff=6
        mov p, 600
        mov h, after
        {STOP[how]}
        halt
after:  guard off
        do 1 {{ p: }}
        mov x, 7
        push 1, x
        halt
    """))
    await c.go(0)
    await c.cycles(3600)                    # between bits six and seven
    if how == "guard":
        c.set_ui(1, 1)
    if how == "idle":
        await c.push(2, [0])
    assert await c.drain(1, 1, 20) == [7]
