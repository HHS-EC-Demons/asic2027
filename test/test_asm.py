# SPDX-License-Identifier: Apache-2.0
"""counts of do can be names, and bad counts are errors"""

import cocotb

from chip import asm


def code(text, **defs):
    return asm.assemble(text, defs=defs).code


@cocotb.test()
async def names_in_do(dut):
    plain = code("do 8 stream { p: put ; p: get }")
    assert code("do N stream { p: put ; p: get }", N=8) == plain
    assert code(".equ BITS 9\ndo BITS-1 stream { p: put ; p: get }") == plain


@cocotb.test()
@cocotb.parametrize(count=["0", "17", "X", "", "stream"])
async def bad_counts(dut, count):
    try:
        code(f"do {count} {{ p: get }}")
    except asm.AsmError:
        return
    raise AssertionError(f"do {count} was accepted")
