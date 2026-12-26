# SPDX-License-Identifier: Apache-2.0
"""small programs with one question each, answered by rtl and by a reference model"""

import cocotb

import asm
from compare import WIRE, Bench, Case, check

START = "wire ck=ui4\n do 1 { rise: }\n"     # ui4 rises at clock 0
ASKS = {}


def ask(name, text, waves=None, high=(), low=(), **kw):
    """waves gives clocks where a wire toggles, ui wires start low and uio wires high"""
    ui = sum(1 << WIRE[w] - 8 for w in high)
    uio = 0xFF & ~sum(1 << WIRE[w] for w in low)
    changes = []
    for w, at in ({"ui4": [0]} | (waves or {})).items():
        v = (uio | ui << 8) >> WIRE[w] & 1
        for k in at:
            v ^= 1
            changes.append((k, WIRE[w], v))
    kw.setdefault("mem", [(0, 8)])
    ASKS[name] = (text, changes, dict(ui=ui, uio=uio, **kw))


def case(name):
    text, changes, kw = ASKS[name]
    prog = asm.assemble(START + text, name)
    for i in range(16):
        prog.data.setdefault(i, 0xEE00 + i)
    return Case(prog, changes, **kw)


@cocotb.test()
async def answers(dut):
    b = Bench(dut)
    await b.start()
    wrong = []
    for name in ASKS:
        rtl, _, bad, _ = await check(b, case(name))
        if bad:
            wrong.append(name)
            trace = {w: [(k - rtl.zero, v) for k, v in t] for w, t in rtl.trace.items()}
            print(f"ASK {name} differs, rtl {rtl.status} mem {[f'{v:x}' for v in rtl.mem.values()]}")
            print(f"ASK    trace {trace} regs {rtl.regs} queues {rtl.queues}")
            for x in bad:
                print(f"ASK    {x}")
        else:
            print(f"ASK {name} agrees")
    assert not wrong, f"{len(wrong)} of {len(ASKS)} differ, {' '.join(wrong)}"
