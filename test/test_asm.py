# SPDX-License-Identifier: Apache-2.0
"""counts of do can be names, and bad counts and reserved names are errors"""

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


@cocotb.test()
async def clean_lines(dut):
    assert code("clean net0, uio2, 4\nclean net1, uio3, N\nhalt", N=9) == code("""
            spawn a
            spawn b
            halt
    a:      wire in=uio2 ck=uio2 out=net0
            mov p, 4
            jmp both
    b:      wire in=uio3 ck=uio3 out=net1
            mov p, 9
    both:   mode
            guard off
            do 1 stream now { edge: ; p: dcopy }
            sync
    """)


@cocotb.test()
async def reserved_names(dut):
    for text in ("zero: halt", "my: halt", ".equ id 3", ".equ K 1\n.equ K 2", "K: halt\n.equ K 2",
                 "clean net0, uio2, 4\nclean net0, uio3, 4", "clean uo0, uio2, 4", "_net0: clean net0, uio2, 4"):
        try:
            code(text)
        except asm.AsmError:
            continue
        raise AssertionError(f"{text!r} was accepted")
