# SPDX-License-Identifier: Apache-2.0
"""where words of a host go on our unfixed chip while threads use memory on nearly every clock"""

import cocotb

from chip import asm, fresh


@cocotb.test()
async def stray(dut):
    c = await fresh(dut)
    old = [100 + i for i in range(72)]
    await c.write(0, old)
    await c.load(asm.assemble("loop: ld x, [99]\n" + "ld y, [98]\n" * 60 + "jmp loop\n"))
    for _ in range(asm.SLOTS):
        await c.go(0)
    for i in range(24):
        await c.write(24 + i, [1000 + i])
        await c.push(1, [2000 + i])
    await c.stop()
    want = old[:24] + [1000 + i for i in range(24)] + old[48:]
    got = await c.read(0, 72)
    print("STRAY at 0", got[0], "lost", [i for i in range(24, 48) if got[i] != want[i]],
          "elsewhere", [(i, v) for i, v in enumerate(got) if v != want[i] and not 24 <= i < 48])
    print("STRAY queue", await c.pull(1, 17))
