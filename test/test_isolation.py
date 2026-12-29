# SPDX-License-Identifier: Apache-2.0
"""a port keeps exact time whatever 13 other threads do"""

import random

import cocotb
from cocotb.triggers import RisingEdge

from chip import asm, fresh

BYTES = 24
BIT = 120

VICTIM = """
.equ BIT %d
        wire out=uo0
        mode lsb
        mov p, BIT
        mov z, 0
        do 1 { now: d1 }
        do 8 { p: d1 }
loop:   do 1 { p: d0 }
        ld io, [z]
        do 8 { p: put }
        do 1 { p: d1 }
        add z, 1
        bne z, %d, loop
        halt
""" % (BIT, BYTES)


def noise(rng, n):
    """endless random work that never touches uo0 or words below 32"""
    out = [f"        wire in=uio{rng.randrange(8)} ck=uio{rng.randrange(8)} out=uio{rng.randrange(8)}",
           f"        mov p, {rng.randint(1, 90)}", f"        mov q, {rng.randint(1, 90)}", "start:"]
    regs = "xyz"
    for i in range(n):
        r, s = rng.choice(regs), rng.choice(regs)
        k = rng.randrange(8)
        if k < 3:
            out.append(f"  {rng.choice(['add', 'sub', 'xor', 'and', 'or'])} {r}, {s}, {rng.randrange(65536)}")
        elif k == 3:
            out.append(f"  st {r}, [{rng.randrange(32, 128)}]")
        elif k == 4:
            out.append(f"  ld {r}, [my+{rng.randrange(16)}]")
        elif k == 5:
            out.append(f"  bset {r}, {rng.randrange(16)}, l{i}")
            out.append(f"  crc {s}, 8, wide")
            out.append(f"l{i}:")
        else:
            a, b = rng.choice(["d0", "d1", "dflip", "put"]), rng.choice(["d0", "dflip", "c0", "get"])
            out.append(f"  do {rng.randint(1, 4)} {{ p: {a} ; q: {b} }}")
    out.append("  jmp start")
    return "\n".join(out) + "\n"


@cocotb.test()
@cocotb.parametrize(others=[0, 7, asm.SLOTS - 1], seed=[1, 2, 3])
async def exact_under_load(dut, others, seed):
    rng = random.Random(seed * 100 + others)
    c = await fresh(dut)
    at = 32
    starts = []
    for _ in range(others):
        # branches hold full addresses, so place each program by padding it
        text = "\n".join(["halt"] * at) + "\n" + noise(rng, 10)
        prog = asm.assemble(text)
        prog.code = prog.code[at:]
        await c.load(prog, at)
        starts.append(at)
        at += len(prog.code)
        assert at <= 512
    data = [rng.randrange(256) for _ in range(BYTES)]
    await c.write(0, data)
    await c.write(256, [rng.getrandbits(16) for _ in range(16 * asm.SLOTS)])    # gates start with unknown bits
    await c.load(asm.assemble(VICTIM))
    for s in starts:
        await c.go(s)

    levels = []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            levels.append(int(dut.uo_out.value) & 1)

    task = cocotb.start_soon(watch())
    await c.frame(6, words=[0])
    await c.cycles((10 * BYTES + 20) * BIT)
    task.cancel()
    first = levels.index(0, levels.index(1))
    want = []
    for b in data:
        want += [0] + [(b >> i) & 1 for i in range(8)] + [1]
    got = levels[first:first + len(want) * BIT]
    wrong = [i for i, v in enumerate(got) if v != want[i // BIT]]
    assert not wrong and len(got) == len(want) * BIT, f"first wrong clock {wrong[:1]}"
    assert (await c.status())["late"] & 1 << others == 0
