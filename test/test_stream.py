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


LATE = """
        wire in=ui1 ck=ui0
        do 1 stream { rise: get }
        mov x, 10
wait:   dec x, wait
        mov io, 2
        mov x, 5
here:   jmp here
"""


@cocotb.test()
async def late_tells_of_a_lost_word(dut):
    """a word which comes on its way beside a write of io costs one of both, and only then `late` is set"""
    c = await fresh(dut)
    prog = asm.assemble(LATE)
    await c.load(prog)
    ends = []
    for clocks in range(70):
        c.set_ui(0, 0)
        await c.frame(6, words=[0])
        await c.cycles(clocks)
        c.set_ui(0, 1)
        await c.cycles(120)
        x, late = (await c.reg(0, 0))[0], (await c.reg(0, 12))[0] >> 3 & 1
        ends.append("lost" if late else "word first" if x != 5 else "write first")
        await c.stop()
    print("STREAM", {e: ends.count(e) for e in ends})
    assert ends == sorted(ends, key=["word first", "lost", "write first"].index)
    assert ends.count("lost") == 2 and ends[0] == "word first" and ends[-1] == "write first"
