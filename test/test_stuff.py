# SPDX-License-Identifier: Apache-2.0
"""which bits get stuffed, and a burst that moves no bits ends, even when one before stopped with a stuffed bit due"""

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


async def sent(c, text, n):
    """levels of uo0 in each of n bits of 40 clocks, after a pulse"""
    await c.load(asm.assemble("wire out=uo0\n mode stuff=3\n mov p, 40\n mov q, 10\n do 1 { now: d1 ; p: d0 }\n" + text + "\n halt"))
    frame = cocotb.start_soon(c.go(0))
    for level in 1, 0:
        while c.uo(0) != level:
            await c.cycles(1)
    await c.cycles(20)
    got = []
    for _ in range(n):
        await c.cycles(40)
        got.append(c.uo(0))
    await frame
    return got


@cocotb.test()
@cocotb.parametrize(act=["put", "putn"])
async def either_event_counts(dut, act):
    """after three ones comes a 0, also if only a second event of each round sends"""
    word, want, ones = 0xF7BD, [], 0
    for i in reversed(range(16)):
        bit = word >> i & 1
        ones = bit * (ones + 1)
        want += [bit, 0] if ones == 3 else [bit]
        ones %= 3
    c = await fresh(dut)
    for clocks, events in (40, f"p: {act}"), (30, f"q: ; p: {act}"):
        got = await sent(c, f"mov p, {clocks}\n mov io, {word}\n do 16 {{ {events} }}", len(want))
        assert got == [b ^ (act == "putn") for b in want], events


@cocotb.test()
async def new_mode_counts_anew(dut):
    """a count of ones goes on in a next burst, unless a program sets mode again"""
    c = await fresh(dut)
    for mode, want in ("", [1, 1, 1, 0, 1, 1, 0]), ("mode stuff=3", [1, 1, 1, 1, 1, 0, 0]):
        got = await sent(c, f"mov io, 3\n do 2 {{ p: put }}\n {mode}\n mov io, 7\n do 3 {{ p: put }}\n do 1 {{ p: d0 }}", len(want))
        assert got == want, mode
