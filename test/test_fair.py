# SPDX-License-Identifier: Apache-2.0
"""families which guess without end take turns, and a host still starts a thread beside these"""

import cocotb

from chip import Chip, asm

BUSY = 6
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


@cocotb.test()
@cocotb.parametrize(event=["rise: get", "p: get is0"])
async def quiet_waits(dut, event):
    """a thread which waits for a queue takes no turns from others, beside its own stream and once this has failed"""
    c = Chip(dut)
    await c.start()
    prog = asm.assemble(f"""
loop:   add  y, 1
        jmp  loop
waits:  wire in=ui0 ck=ui0
        mov  p, 50
        do 1 stream {{ {event} }}         # ui0 is high, so is0 fails, and never rises
        pull x, 1                       # no word ever comes
        halt
""")
    await c.load(prog)
    for _ in range(BUSY):
        await c.go(prog.labels["loop"])

    async def turns():
        was = [(await c.reg(i, 1))[0] for i in range(BUSY)]
        await c.cycles(3000)
        return [(await c.reg(i, 1))[0] - a & 0xFFFF for i, a in enumerate(was)]

    alone = await turns()
    await c.go(prog.labels["waits"])
    await c.cycles(200)
    beside = await turns()
    print(f"FAIR {BUSY} busy threads counted {alone}, and {beside} beside a thread which waits")
    assert min(beside) > 0.97 * min(alone)
