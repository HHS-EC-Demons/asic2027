# SPDX-License-Identifier: Apache-2.0
"""places where chip and docs/isa.md differ, each test here fails until one of them changes"""

import cocotb

import asm
from chip import fresh


@cocotb.test(expect_fail=True)
async def crc_leaves_y_alone(dut):
    """a crc without wide is held in x, yet bits of y move into it"""
    c = await fresh(dut)
    await c.load(asm.assemble("""
        mov z, 0x31
        mov y, 0
        mov x, 0
        crc z, 8, slot1
        push 1, x
        mov y, 0x1234
        mov x, 0
        crc z, 8, slot1
        push 1, x
        halt
    """, "crc"))
    await c.go()
    a, b = await c.drain(1, 2)
    assert a == b
