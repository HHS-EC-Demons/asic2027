# SPDX-License-Identifier: Apache-2.0
"""behavior missing from docs/isa.md, each test should start to pass once chip or manual changes"""

import cocotb

from chip import asm, fresh


async def run(c, text):
    await c.load(asm.assemble(text))
    await c.go(0)
    await c.cycles(300)


@cocotb.test(expect_fail=True)
async def narrow_crc_ignores_y(dut):
    """without wide, y still shifts into x, so programs must clear it first"""
    c = await fresh(dut)
    await run(c, """
        mov x, 0
        mov y, 1
        mov z, 0
        crc z, 8
        push 1, x
        halt
    """)
    assert await c.pull(1) == [0]


@cocotb.test(expect_fail=True)
async def do_without_put_keeps_io(dut):
    """a do that sends nothing still takes a waiting word, and next put sends 0"""
    c = await fresh(dut)
    await run(c, """
        wire out=uo0
        mov p, 60
        mov io, 1
        do 1 { now: d0 }
        do 1 { p: put }
        halt
    """)
    assert c.uo(0) == 1
