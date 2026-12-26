# SPDX-License-Identifier: Apache-2.0

import cocotb

import asm
from chip import fresh

STEP = """
        mov x, 0xffff
        mov y, Y
        mov z, 0x31
        crc z, 8, slot1
        push 1, x
        push 1, y
        halt
"""


def crc16(data, poly=0xA001):
    c = 0xFFFF
    for b in data:
        for i in range(8):
            c = c >> 1 ^ (poly if (c ^ b >> i) & 1 else 0)
    return c


@cocotb.test()
@cocotb.parametrize(y=[0, 0x1234])
async def short_crc_leaves_y_out(dut, y):
    """without wide a crc lives in x alone, so y must not leak into it"""
    c = await fresh(dut)
    await c.load(asm.assemble(STEP, defs={"Y": y}))
    await c.go()
    assert await c.drain(1, 2, 20) == [crc16([0x31]), y]
