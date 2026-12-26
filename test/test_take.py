# SPDX-License-Identifier: Apache-2.0
"""a burst takes a waiting word even when it sends nothing"""

import cocotb

from chip import asm, fresh


async def run(c, text):
    await c.load(asm.assemble(text))
    await c.go(0)
    await c.cycles(300)


@cocotb.test()
async def do_without_put_takes_io(dut):
    """so next put has nothing left and sends 0"""
    c = await fresh(dut)
    await run(c, """
        wire out=uo0
        mov p, 60
        mov io, 1
        do 1 { now: d1 }
        do 1 { p: put }
        halt
    """)
    assert c.uo(0) == 0


@cocotb.test()
async def idle_empties_io(dut):
    """a handler can load io again after a word was left waiting"""
    c = await fresh(dut)
    await run(c, """
        wire out=uo0
        mov p, 60
        mov io, 1
        idle
        mov io, 0
        do 1 { now: put }
        halt
    """)
    assert c.uo(0) == 0
