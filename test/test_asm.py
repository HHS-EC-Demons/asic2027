# SPDX-License-Identifier: Apache-2.0
"""counts of do can be names, and bad counts, reserved names and programs which clash are errors"""

import os
import re

import cocotb

from chip import ROOT, asm
import join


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


@cocotb.test()
async def several_programs(dut):
    """names of one program are its own, names above all programs hold in each, and threads of clean lines stand behind their program"""
    one = asm.assemble(".equ N 5\n.program one\nl: mov x, N\njmp l\n.program two\n.equ M N+1\nl: mov x, M\njmp l")
    assert one.code == code("a: mov x, 5\njmp a\nb: mov x, 6\njmp b")
    assert one.starts == {"one": 0, "two": 2} and one.labels == {"one": 0, "one.l": 0, "two": 2, "two.l": 2}
    parts = "clean net0, uio2, 4\nhalt", "clean net1, uio3, 5\nhalt"
    first = code(parts[0])
    assert code(f".program one\n{parts[0]}\n.program two\n{parts[1]}") == first + asm.assemble(parts[1], first=len(first)).code


@cocotb.test()
async def joined_programs(dut):
    """one behind another gives same words as behind as many halts, and nine programs take a whole chip"""
    with open(os.path.join(ROOT, "programs", "eight.txt")) as f:
        parts = join.plan(f.read())
    placed, used = join.join(parts)
    for at, prog, text in placed:
        defs = {k: v for k, v in prog.names.items() if k.isupper()}
        assert prog.code == asm.assemble("halt\n" * at + text, defs=defs).code[at:]
    one = asm.assemble(join.source(parts))
    assert one.code == [w for _, prog, _ in placed for w in prog.code]
    assert list(one.starts.items()) == [(name, at) for (name, *_), (at, *_) in zip(parts, placed)]
    assert one.data == {k: v for _, prog, _ in placed for k, v in prog.data.items()}
    assert sum(u["threads"] for u in used) == asm.SLOTS
    wires, queues = [set().union(*(u[k] for u in used for k in ways)) for ways in (("drives", "hears"), ("pushes", "pulls"))]
    assert queues == set(range(8)) and wires >= set(join.NETS) | set(join.WIRES) - {"ui0", "ui1"}


@cocotb.test()
async def clashes(dut):
    """a plan which cannot work stops, and what this error proposes repairs a plan"""
    def error(plan):
        try:
            join.join(join.plan(plan))
        except asm.AsmError as e:
            return str(e)

    for plan, says in {
        "uart_tx; ws2812_tx": "both drive uo0, write uo0=uo1 behind ws2812_tx",
        "uart_rx; nec_rx": "both push queue 1, write queue1=0 behind nec_rx",
        "uart_tx; uart_tx uo0=uo1": "both pull queue 0, write queue0=1 behind uart_tx",
        "i2c_eeprom; i2c_regs uio2=uio4 uio3=uio5": "both drive net0, write net0=net2 behind i2c_regs",
        "eth; uart_tx uo0=uo4 queue0=4": "memory of queue 4 of uart_tx, write queue0=6 behind uart_tx",
    }.items():
        lines = plan.split("; ")
        assert says in (error("\n".join(lines)) or ""), error("\n".join(lines))
        for _ in range(6):
            e = error("\n".join(lines))
            if not e or not (m := re.search(r"write (\w+=\w+) behind", e)):
                break
            old = m[1].split("=")[0] + "="
            lines[-1] = " ".join([w for w in lines[-1].split() if not w.startswith(old)] + [m[1]])
        assert e is None or "write" not in e, e
    most = "; uart_tx; uart_rx; uart_rx ui0=ui1 queue1=2"
    assert error(("flash_guess threads=11" + most).replace("; ", "\n")) is None
    # a thread takes a lowest free slot, so pages of slots behind three threads stay free
    box = "jtag_host uio2=uio4 uio3=uio5\nps2_device queue0=2 queue1=3 BOX="
    assert "may keep a private page" in error(box + "303") and error(box + "304") is None
    for plan, says in {
        "quadrature; swd_target": "both use data word 0, write LO= and a free word",
        "audio_ctrl; nec_rx queue1=3": "nec_rx may keep a private page, write OUT= and a free word",
        "nine; uart_tx": "uart_tx has 10 instructions, at most 0 fit",
        "flash_guess" + most: "up to 15 threads and a chip has 14",
        "ps2_device uio2=uio6": "its wires have to stay",
        "nope": "programs holds no nope.s",
        "uart_tx queue0=9": "line 1, cannot read queue0=9",
    }.items():
        assert says in (error(plan.replace("; ", "\n")) or ""), error(plan.replace("; ", "\n"))
