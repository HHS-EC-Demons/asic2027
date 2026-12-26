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

ask("pad to pad", """
        wire ck=ui1 out=uo0
        mov p, 7
        do 1 { rise: d1 ; p: d0 }
        do 1 { p: d1 }
        sync
        mov x, t
        st x, [0]
""", {"ui1": [100]})
ask("time of an edge", "sync\n mov x, t\n st x, [0]\n")
ask("edges while no burst runs", """
        wire ck=ui1 out=uo0
        mov p, 9
        do 1 { rise: d1 }
        do 1 { fall: d0 }
        do 1 { p: d1 }
""", {"ui1": [100, 101, 200, 210]})
ask("high long before", """
        wire ck=ui1 out=uo0
        mov p, 20
        mov q, 100
        do 1 { q: d1 }
        do 1 { high: d0 }
        sync
        mov x, t
        do 1 { q: d1 }
        st x, [0]
""", {"ui1": [10]})
ask("high after a rise", """
        wire ck=ui1 out=uo0
        mov p, 20
        mov q, 100
        do 2 { high: d1 ; q: d0 }
        do 1 { q: d1 }
        sync
        mov x, t
        st x, [0]
""", {"ui1": [10, 25, 40, 90]})
ask("two gets each round", """
        wire in=ui1
        mov p, 20
        do 4 { p: get ; p: get }
        mov x, io
        st x, [0]
""", {"ui1": [15, 35, 75, 115, 135]})
ask("two puts each round", """
        wire out=uo0
        mov p, 20
        mov io, 0xA5
        do 4 { p: put ; p: put }
        mov io, 0xA5
        do 4 { p: putn ; p: put }
        mode lsb
        mov io, 0xA5
        do 4 { p: put ; p: d0 }
""")
ask("get and put", """
        wire in=ui1 out=uo0
        mov p, 20
        mov io, 0xABC5
        do 5 { p: put ; p: get }
        mov x, io
        st x, [0]
        mode lsb
        mov io, 0xABC5
        do 5 { p: put ; p: get }
        mov x, io
        st x, [1]
        mov io, 0xABC5
        do 5 { p: get }
        mov x, io
        st x, [2]
""", {"ui1": [50, 90, 130, 290, 370, 450]})
ask("nrzi out", """
        wire out=uo0
        mode nrzi
        mov p, 20
        mov io, 0xA5
        do 8 { p: put }
        do 1 { p: d1 }
        mov io, 0xA5
        do 8 { p: put }
        do 1 { p: dz }
        mov io, 0xA5
        do 8 { p: putn }
""")
ask("nrzi out after release", """
        wire out=uio0
        mode nrzi
        mov p, 20
        mov io, 0xA5
        do 4 { p: put }
        do 1 { p: d0 }
        do 1 { p: dz }
        mov io, 1
        do 4 { p: put }
""")
ask("nrzi in, line starts high", """
        wire in=ui1
        mode nrzi
        mov p, 20
        do 4 { p: get }
        mov x, io
        st x, [0]
        do 4 { p: get }
        mov x, io
        st x, [1]
""", {"ui1": [30, 70, 110]}, high=["ui1"])
ask("nrzi in, line starts low", """
        wire in=ui1
        mode nrzi
        mov p, 20
        do 4 { p: get }
        mov x, io
        st x, [0]
""", {"ui1": [30, 70, 110]})
ask("diff out", """
        wire ck=uio1 out=uio0
        mode diff
        mov p, 20
        mov io, 5
        do 4 { p: put }
        do 1 { p: d0 ; p: dz }
        do 1 { p: dflip ; p: c0 }
""")
ask("stuffed ones out", """
        wire out=uo0
        mode stuff=3
        mov p, 20
        mov io, 0b11111011
        do 8 { p: put }
        do 1 { p: d0 ; p: d1 }
        mov io, 0b0111
        do 4 { p: put }
        do 1 { p: d1 ; p: d0 }
        mov io, 0b1011
        do 4 { p: put }
        do 1 { p: d0 ; p: d1 }
""")
ask("stuffed same bits out", """
        wire out=uo0
        mode stuff=3 same
        mov p, 20
        mov io, 0b00000111
        do 8 { p: put }
        do 1 { p: d0 ; p: d1 }
        mov io, 0b1000
        do 4 { p: put }
        do 1 { p: d1 ; p: d0 }
        mov io, 0b1111
        do 4 { p: put }
""")
ask("stuffed ones in", """
        wire in=ui1 out=uo0
        mode stuff=3
        mov p, 20
        do 4 { p: get }
        mov x, io
        st x, [0]
        do 4 { p: get }
        mov x, io
        st x, [1]
        do 1 { p: d1 }
""", {"ui1": [15, 75, 95, 115, 135]})
ask("missing stuffed bit", """
        wire in=ui1 out=uo0
        mode stuff=3
        mov p, 20
        mov h, bad
        do 8 { p: get }
        mov x, io
        st x, [0]
        do 1 { p: d1 }
        halt
bad:    st x, [1]
        do 1 { p: d1 ; p: d0 }
""", {"ui1": [15]})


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
