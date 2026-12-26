# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from chip import fresh
from pulse import start_all, trace_uo, us


@cocotb.test()
async def senders(dut):
    """three senders at once, 8 bit address, 16 bit address and repeat codes"""
    c = await fresh(dut)
    await start_all(c, "nec_tx", *[("nec_tx", {"net0": f"net{i}", "uo0": f"uo{i}", 0: q})
                                   for i, q in ((1, 5), (2, 6))], FRAME=128)
    outs = [trace_uo(c, i) for i in range(3)]
    await c.push(0, [0x16, 0x04])
    await c.push(5, [0xE8, 0x0100])
    await c.push(6, [0x100, 0x100])
    await us(86000)
    wants = ir.nec(0x16, 0x04), ir.nec(0xE8, 0x0100, True)
    for out, want in zip(outs, wants):
        ir.check(ir.spans(ir.bursts(out, 38)), want, 38)
    marks = ir.bursts(outs[2], 38)
    assert len(marks) == 4
    assert abs(marks[2][0] - marks[0][0] - 72000) < 50      # 128 units, 192 outside tests
    for pair in marks[:2], marks[2:]:
        ir.check(ir.spans(pair), ir.NEC_REPEAT, 38)
    assert (await c.status())["late"] == 0
