# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import asm, fresh

WRITE = """
        wire out=uo0
        mov p, WAIT
        mov io, 1
        do 1 stream { now: put ; p: }
        mov io, 1
        mov x, stat
        st x, [0]
        halt
"""


@cocotb.test()
async def write_as_a_stream_ends(dut):
    """a word written on any clock is either taken by a stream or still waiting"""
    c = await fresh(dut)
    lost = []
    for wait in range(1, 61):
        await c.load(asm.assemble(WRITE, "write", {"WAIT": wait}))
        await c.go(0)
        stat = (await c.read(0))[0]
        if not stat & 4 and stat & 3 != 1:
            lost.append(wait)
    assert lost == [], f"word lost when a stream lasts {lost} clocks"
