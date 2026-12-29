# SPDX-License-Identifier: Apache-2.0
"""small programs with one question each, answered by rtl and by a reference model"""

import itertools
import time
import traceback

import cocotb

import fuzz
import plants

from chip import asm
from compare import OUT, WIRE, Bench, Case, check, judge, on_rtl, replay
from model import SLOTS, Model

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
    prog = asm.assemble(START + text + "\n halt\n", name)
    for i in range(16):
        prog.data.setdefault(i, 0xEE00 + i)
    asks = [(*x, prog.labels.get(word, word)) for *x, word in kw.get("asks", ())]
    return Case(prog, changes, **kw | {"asks": asks})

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
        do 1 { p: d0 c0 ; p: d1 c1 }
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

ask("compute corners", """
        mov x, 0x8421
        mov y, 17
        shl z, x, y
        st z, [0]
        shr z, x, y
        st z, [1]
        shl z, x, 16
        st z, [2]
        mov z, pc
        st z, [3]
        jal z, next
next:   st z, [4]
        par z, x, 0x0421
        st z, [5]
        rev z, x, 5
        st z, [6]
        mov x, 0
        dec x, over
        mov x, 77
over:   st x, [7]
""")
ask("address corners", """
        mov z, 521
        mov x, 0x1111
        st x, [my+z]
        st x, [my+18]
        mov x, 0x2222
        mov z, 514
        st x, [z]
        mov x, 0x3333
        mov z, 0xFFFE
        st x, [z+3]
        ld y, [my+2]
        st y, [3]
""", mem=[(0, 8), (258, 1), (265, 1)])
ask("state word", """
        wire in=ui1 out=uo0
        mov p, 100
        mov x, stat
        st x, [0]
        mov io, 5
        mov x, stat
        st x, [1]
        do 1 { p: put }
        mov x, stat
        st x, [2]
        sync
        mov x, stat
        st x, [3]
        do 1 { p: get }
        sync
        mov x, stat
        st x, [4]
        mov io, 6
        mov x, stat
        st x, [5]
        mov y, io
        st y, [6]
        mov x, stat
        st x, [7]
""", high=["ui1"])
ask("read back own word", "mov io, 5\n mov x, io\n st x, [0]\n")
ask("word survives a later burst", """
        wire in=ui1 out=uo0
        mov p, 30
        do 2 { p: get }
        do 1 { p: d1 }
        mov x, io
        mov y, t
        st x, [0]
        st y, [1]
""", high=["ui1"])
ask("bad stop bit", """
        wire in=ui1 out=uo0
        mov p, 30
        mov h, bad
        do 2 { p: get }
        do 1 { p: is0 d1 }
        mov x, io
        st x, [0]
        mov x, 1
        st x, [1]
        halt
bad:    mov x, t
        st x, [2]
        mov x, stat
        st x, [3]
        do 1 { p: d1 }
""", high=["ui1"])
ask("fail with nothing to stop for", """
        wire in=ui1 out=uo0
        mov p, 30
        mov h, bad
        do 1 { p: is0 }
        mov x, 40
spin:   st x, [0]
        dec x, spin
        mov x, 1
        st x, [1]
        halt
bad:    st x, [2]
""", high=["ui1"])
ask("limit", """
        wire ck=ui1 out=uo0
        mode limit
        mov p, 30
        mov q, 60
        mov h, bad
        do 2 { rise: d1 ; fall: d0 }
        halt
bad:    do 1 { p: d1 ; p: d0 }
        sync
        mov x, t
        st x, [0]
""", {"ui1": [50, 100]})
ask("limit meets an edge", """
        wire ck=ui1 out=uo0
        mode limit
        mov q, 60
        do 1 { rise: d1 }
""", {"ui1": [60]})
ask("edge right after a limit", """
        wire ck=ui1 out=uo0
        mode limit
        mov q, 60
        mov h, bad
        do 1 { rise: d1 }
        halt
bad:    st q, [0]
""", {"ui1": [61]})
ask("guard already met", """
        wire ck=ui2 out=uo0
        guard ui1 high
        mov p, 30
        mov q, 200
        mov h, bad
        do 1 { q: d1 }
        halt
bad:    guard off
        do 1 { p: d1 ; p: d0 }
        sync
        mov x, t
        st x, [0]
""", high=["ui1"])
ask("guard later", """
        wire ck=ui2 out=uo0
        guard ui1 high
        mov p, 30
        mov q, 200
        mov h, bad
        do 1 { p: d1 }
        do 1 { q: d0 }
        halt
bad:    guard off
        do 1 { q: d0 ; p: d1 }
        sync
        mov x, t
        st x, [0]
""", {"ui1": [100]})
ask("same until an edge", """
        wire in=ui1 ck=ui2 out=uo0
        mov p, 30
        mov q, 100
        mov h, bad
        do 4 { rise: get ; fall: issame d1 }
        halt
bad:    do 1 { q: d1 ; p: d0 }
        sync
        mov x, t
        st x, [0]
""", {"ui1": [45, 150], "ui2": [20, 45, 80, 100, 130, 180]})

ask("slots of copies", """
        fork 5
        mov y, id
        st x, [my]
        st y, [my+1]
        solo
""", mem=[(256 + 16 * i, 2) for i in range(5)])
ask("last copy left", """
        wire in=ui1 out=uo0
        mov p, 40
        mov q, 100
        fork 3
        beq x, 0, one
        beq x, 1, two
        do 1 { p: d1 ; q: is1 }
        do 1 { p: d0 ; p: d1 }
        solo
        st x, [0]
        halt
one:    do 1 { p: d0 ; p: is1 }
two:    do 1 { p: d1 ; q: is0 }
        do 1 { p: d0 }
""", {"ui1": [90]})
ask("pin change on last clock together", """
        wire in=ui1 out=uo0
        mov p, 40
        mov q, 100
        fork 2
        beq x, 0, one
        do 4 { p: dflip }
        solo
        st x, [0]
        halt
one:    do 2 { p: }
        do 1 { p: is1 }
""")
ask("all copies fail", """
        wire in=ui1 out=uo0
        mov p, 40
        mov h, bad
        fork 4
        do 1 { p: d1 }
        do 1 { p: is1 }
        halt
bad:    st x, [0]
        mov y, t
        st y, [1]
        mov y, id
        st y, [2]
        do 1 { p: }
        do 1 { p: d1 ; p: d0 }
""")
ask("cut", """
        wire out=uo0
        mov p, 90
        fork 4
        claim x >= 2
        beq x, 3, go
        solo
go:     do 1 { p: d1 ; p: d0 }
        cut
        st x, [0]
""")
ask("copies of a running burst", """
        wire out=uo0 in=ui1
        mov p, 200
        do 2 { p: d1 ; p: d0 }
        fork 2
        do 1 { p: d1 }
        claim x == 1
        st x, [0]
""")
ask("pin levels", """
        wire out=uio0 ck=uio1
        mov p, 100
        pin uio0, low
        do 1 { p: }
        pin uio0, high
        do 1 { p: }
        mode od
        pin uio0, high
        do 1 { p: d0 c0 }
        do 1 { p: d1 c1 }
        do 1 { p: dflip }
        do 1 { p: dflip }
        do 1 { p: dz cz }
        do 1 { p: dflip }
""")
ask("release an output only pin", """
        wire out=uo0 ck=uo1
        mov p, 100
        do 1 { p: d1 c1 }
        do 1 { p: dz cz }
        do 1 { p: dflip }
        do 1 { p: d1 }
        pin uo0, off
        do 1 { p: dflip }
""")
ask("net levels", """
        wire in=net0 ck=net1 out=net0
        mov p, 50
        mov y, 0
        do 1 { p: get }
        push 0, io
        do 1 { p: d1 }
        do 1 { p: get }
        push 0, io
        do 1 { p: d0 }
        do 1 { p: get }
        push 0, io
        do 1 { p: dz }
        do 1 { p: get }
        push 0, io
""", mem=[])
ask("net delay", """
        spawn other
        wire ck=net0 out=uo0
        do 2 { edge: dflip }
        sync
        mov x, t
        st x, [0]
        halt
other:  wire out=net0
        mov p, 200
        mov q, 300
        do 1 { p: d1 ; q: d0 }
        do 1 { q: d1 }
        do 1 { q: d0 }
        sync
        mov x, t
        st x, [1]
""")
ask("own output claims", """
        wire in=uio0 out=uio0
        mov p, 40
        mov h, bad
        do 1 { p: d0 ; p: isout }
        do 1 { p: d1 ; p: isout }
        do 1 { p: dz ; p: isout }
        sync
        mov x, 1
        st x, [0]
        do 1 { p: d0 ; p: isout d1 }
        do 1 { p: isout }
        sync
        mov x, 2
        st x, [0]
        do 1 { p: isout }
        halt
bad:    mov x, t
        st x, [1]
""", {"uio0": [500]})
ask("compare with a word", """
        wire in=ui1 out=uo0
        mov p, 40
        mov h, bad
        mov io, 0b1101
        do 4 { p: ismatch dflip }
        sync
        mov x, 1
        st x, [0]
        mov io, 0b1101
        do 4 { p: ismatch dflip }
        halt
bad:    mov x, t
        st x, [1]
""", {"ui1": [30, 90, 130, 260]})

ask("word written twice", """
        wire out=uo0
        mov p, 40
        mov io, 1
        do 1 { p: d0 }
        mov io, 2
        do 2 { p: put }
        mov x, 1
        st x, [0]
""")
ask("send without a word", """
        wire out=uo0
        mov p, 40
        mov io, 0xA5C3
        do 8 { p: put }
        do 8 { p: put }
        do 4 { p: put }
""")
ask("stream out", """
        wire out=uo0
        mov p, 30
        mov io, 0xA5
        do 8 stream { p: put }
        mov io, 0x3C
        mov io, 0x81
        do 1 { p: d1 }
        do 1 { p: d0 }
        sync
        mov x, t
        st x, [0]
""")
ask("stream in ends at a claim", """
        wire in=ui1 out=uo0
        mov p, 30
        mov z, 0
        mov h, bad
        do 4 stream { p: get ; p: is1 }
loop:   mov x, io
        st x, [z]
        add z, 1
        jmp loop
bad:    mov x, t
        st x, [6]
        st z, [7]
        do 1 { p: d1 }
""", {"ui1": [100, 130, 160, 190, 340, 370, 620]}, high=["ui1"])
ask("stream in and idle", """
        wire in=ui1 out=uo0
        mov p, 30
        do 4 stream { p: get }
        mov x, io
        st x, [0]
        mov x, io
        st x, [1]
        idle
        do 1 { p: d1 }
        sync
        mov x, t
        st x, [2]
""", {"ui1": [40, 100, 160, 190]}, high=["ui1"])
ask("stream both ways", """
        wire in=ui1 out=uo0
        mov p, 30
        mov io, 0xA5
        do 8 stream { p: put ; p: get }
        mov io, 0x3C
        mov x, io
        mov y, io
        st x, [0]
        st y, [1]
""", {"ui1": [100, 160, 290, 340, 400, 550, 640]})
ask("sync moves timing", """
        wire in=ui1 ck=ui1 out=uo0
        mode sync
        mov p, 40
        mov q, 20
        do 8 { p: get dflip }
        mov x, io
        st x, [0]
        do 1 { p: d1 ; q: d0 }
        sync
        mov y, t
        st y, [1]
""", {"ui1": [50, 95, 177, 180, 260]})
ask("overdue", """
        wire out=uo0
        mov p, 1
        mov q, 300
        mov x, 40
spin:   dec x, spin
        do 1 { p: d1 ; q: d0 }
        do 1 { q: d1 }
        sync
        mov y, t
        st y, [0]
""")
ask("long overdue", """
        wire out=uo0
        mov p, 1
        mov q, 300
        mov x, 12000
spin:   dec x, spin
        do 1 { p: d1 ; q: d0 }
        do 1 { q: d1 }
""", end=45000)
ask("no delay", """
        wire out=uo0 ck=uo1
        mov p, 0
        mov q, 100
        do 1 { q: d1 ; p: c1 }
        do 1 { q: d0 }
""")
ask("spawn", """
        wire out=uo0
        mov p, 100
        mov q, 200
        mov h, 9
        mov y, 0x55
        do 1 { q: d1 }
        sync
        spawn other
        mov x, 1
        st x, [0]
        halt
other:  do 1 { p: d0 }
        st y, [1]
        mov x, t
        st x, [2]
""")
ask("x after spawn", """
        mov x, 7
        spawn other
        st x, [0]
        halt
other:  st x, [1]
""")
ask("wire beside a burst", """
        wire ck=ui1 out=uo0             # low, and first flip gives high
        do 2 stream { edge: dflip }
        wire ck=uio1 out=uo0            # high
        wire ck=uio2 out=uo0            # high too, so no edge
        wire ck=ui2 out=uo0
        wire ck=uio3 out=uo0
""")
ask("mode beside a burst", """
        wire ck=ui1 out=uo0
        do 1 stream { edge: dflip }
        mode inv_ck
        mode inv_ck lsb
        mode
        mode inv_ck
        mode
""")
ask("claim after a failed stream", """
        wire in=ui1 out=uo0
        mov h, bad
        mov p, 5
        do 1 stream { p: get is1 }      # fails, and only a later do shows that
        mov x, 20
wait:   dec x, wait
        claim x == 1                    # so this one gets there first
        halt
bad:    add y, y, 1
        do 1 { now: }                   # here once more
        st y, [0]
""")
ask("rewind after a failed stream", """
        wire in=ui1 out=uo0
        mov h, bad
        mov p, 5
        do 1 stream { p: get is1 }
        mov x, 20
wait:   dec x, wait
        rewind 8                        # nothing was marked
        halt
bad:    add y, y, 1
        do 1 { now: }
        st y, [0]
""")
ask("tape mode beside a burst", """
        wire in=ui1 out=uo0
        mark ui0
        mov p, 60
        mov x, 30
wait:   dec x, wait
        mode tape
        rewind 2
        do 2 stream { p: d1 get ; p: d0 }
        mode                            # delays go on in real time
        mov y, io
        st y, [0]
        mode tape
        do 2 stream { p: d1 get ; p: d0 }
        mov x, 40
more:   dec x, more
        mode
""", {"ui1": [30, 80, 100, 150, 220, 300]})
ask("setting written beside a burst", """
        wire in=ui1 out=uo0
        mov p, 100
        do 2 { p: d1 ; p: d0 }
        mov p, 30
        wire in=ui1 out=uo1
        mode inv_out
        do 1 { p: d1 }
        mov x, t
        st x, [0]
""")
ask("handler written beside a burst", """
        wire in=ui1 out=uo0
        mov p, 300
        mov h, one
        do 1 { p: is1 }
        mov h, two
        sync
        halt
one:    mov x, 1
        st x, [0]
        halt
two:    mov x, 2
        st x, [0]
""")
ask("queues", """
        push 0, id
        push 0, p
        mov x, 5
        push 3, x
        push 3, x
        pull y, 3
        mov x, 20
fill:   push 5, x
        dec x, fill
""", mem=[(0, 1), (128, 2), (176, 2), (208, 16)])
ask("irq", "irq\n")
ask("four reads of one crc", """
        mov x, 0
        crc id, 8
        mov x, 0x1234
        mov y, 0x5678
        crc y, 8, slot1
        st x, [0]
        mov x, 0x1234
        crc y, 8, slot1, wide
        st x, [1]
        st y, [2]
        crc p, 1, slot0
        st x, [3]
""", polys=(0xA001, 0xEDB88320))

ask("rise while waiting for high", """
        wire ck=ui1 out=uo0
        mov p, 20
        mov q, 100
        do 2 { high: d0 ; q: d1 }
""", {"ui1": [45, 50, 60, 185, 190]})
ask("release a low output only pin", """
        wire out=uo0
        mov p, 100
        do 1 { p: d0 ; p: dz }
        do 1 { p: d0 }
        pin uo0, off
        do 1 { p: dcopy }
""")
ask("flip after moving to another wire", """
        wire out=uo0
        mov p, 100
        do 1 { p: d0 }
        wire out=uo1
        do 1 { p: d1 }
        wire out=uo0
        do 1 { p: dflip ; p: dflip }
        do 1 { p: d1 }
        pin uo0, low
        do 1 { p: dflip }
""")
ask("mode clears a run of ones", """
        wire out=uo0
        mode stuff=3
        mov p, 80
        mov io, 3
        do 2 { p: put }
        mode stuff=3
        mov io, 7
        do 4 { p: put }
        do 1 { p: d1 }
""")
ask("bits after a wrong stuffed bit", """
        wire in=ui1 out=uo0
        mode stuff=3
        mov p, 80
        mov h, bad
        do 4 { p: get }
        halt
bad:    mov h, worse
        do 4 { p: get dflip }
        mov x, io
        st x, [0]
        halt
worse:  mov x, 1
        st x, [1]
""", {"ui1": [15, 360, 440]})
ask("overdue by most of a count", """
        wire out=uo0
        mov p, 40000
        mov q, 300
        spawn other
        pull x, 1
        mov p, 1
        do 1 { p: d0 ; q: d1 }
        sync
        mov x, t
        st x, [0]
        halt
other:  do 1 { p: }
        push 1, x
""", end=80000)
ask("settings written beside a stream", """
        wire in=ui1 out=uo0
        mov p, 100
        do 4 stream { p: get dflip }
        mov x, io
        mov p, 50
        mov x, io
        wire in=ui1 out=uo1
        mov x, io
        idle
        st x, [0]
""", {"ui1": [130, 230, 300, 420, 700]}, end=3000)
ask("stream overrun", """
        wire in=ui1
        mov p, 10
        do 4 stream { p: get }
        mov x, 300
spin:   dec x, spin
        idle
        mov x, stat
        st x, [0]
        mov x, io
        st x, [1]
""", {"ui1": [50, 90, 130, 150]}, end=8000)
ask("claims with actions of a lone thread", """
        wire in=ui1 out=uo0 ck=uo1
        mov p, 100
        mov h, bad
        do 1 { p: d1 c1 }
        do 1 { p: is1 d0 c0 }
        halt
bad:    do 1 { p: }
""")
ask("too few free slots", """
        spawn other
        fork ALL
        mov y, 1
        st y, [my+1]
        halt
other:  mov p, 1000
        do 1 { p: }
""".replace("ALL", str(asm.SLOTS)), mem=[(0, 1)], end=3000)
ask("stuffed bit that ends a stream word", """
        wire in=ui1 out=uo0
        mode stuff=3
        mov p, 60
        mov io, 7
        do 3 stream { p: put }
        mov io, 5
        sync
        do 1 { p: d1 }
        do 3 stream { p: get dflip }
        mov x, io
        st x, [0]
        mov x, io
        idle
        st x, [1]
""", {"ui1": [10, 690, 750]}, end=3000)

ask("words nobody reads", """
        wire in=ui1 out=uo0
        mov p, 25
        do 4 stream { p: get dflip }
        mov x, 300
spin:   dec x, spin
        mov x, io
        st x, [0]
        mov x, io
        st x, [1]
        mov x, io
        st x, [2]
        mov x, stat
        st x, [3]
""", {"ui1": [50, 90, 130, 150, 260, 310, 440, 480, 600, 700, 6000]}, end=8000)
ask("idle with a word unread", """
        wire in=ui1 out=uo0
        mov p, 100
        do 2 stream { p: get }
        mov x, io
        mov q, t
        st q, [4]
        mov z, 20
spin:   dec z, spin
        mov y, stat
        idle
        mov z, stat
        st x, [0]
        st y, [1]
        st z, [2]
        do 2 { p: d0 ; p: d1 }
        mov y, t
        st y, [3]
""", {"ui1": [50, 250, 350]}, end=3000)
ask("idle with a word to send", """
        wire out=uo0
        mov p, 100
        mov io, 1
        do 2 stream { p: put }
        mov io, 2
        idle
        mov x, stat
        st x, [0]
        do 2 { p: put }
        do 2 { p: d0 ; p: d1 }
""", end=3000)
ask("idle after a stream failed", """
        wire in=ui1 out=uo0
        mov p, 30
        mov h, bad
        do 2 stream { p: get is0 }
        mov z, 100
spin:   dec z, spin
        idle
        mov x, 1
        st x, [0]
        sync
        mov x, 2
        st x, [0]
        halt
bad:    mov x, stat
        st x, [1]
        mov x, t
        st x, [2]
""", {"ui1": [100]}, end=3000)
ask("claim fails beside a stream", """
        wire in=ui1 out=uo0
        mov p, 30
        mov h, bad
        do 2 stream { p: get dflip }
        mov x, io
        fail
bad:    mov x, stat
        st x, [0]
        mov x, io
        st x, [1]
        idle
""", {"ui1": [100]}, end=3000)
ask("polynomials after reset", """
        mov x, 0
        mov y, 0
        mov z, 1
        crc z, 1, slot0, wide
        st x, [0]
        st y, [1]
        mov x, 0
        mov y, 0
        crc z, 1, slot1, wide
        st x, [2]
        st y, [3]
""")
ask("short crc with a long polynomial", """
        mov x, 0x1234
        mov y, 0xFFFF
        crc y, 8
        st x, [0]
""", polys=(0xEDB88320, 0))
ask("words nobody reads in time", """
        wire in=ui1 out=uo0
        mov p, 25
        do 4 stream { p: get dflip }
poll:   mov x, pins             # ui2 rises at 1000
        bclr x, 10, poll
        mov x, io
        st x, [0]
        mov x, io
        st x, [1]
        idle
        mov x, stat
        st x, [2]
""", {"ui1": [50, 90, 130, 150, 260, 310, 440, 480, 600, 700, 1040, 1100], "ui2": [1000]})
ask("edge moves timing past a first event", """
        wire in=ui1 ck=ui1 out=uo0
        mode sync
        mov p, 60
        mov q, 40
        do 3 { p: d0 ; p: d1 get }
        mov x, io
        st x, [0]
        do 2 { p: dflip }
""", {"ui1": [90, 200, 263, 330]})
ask("edge as an event is due", """
        wire in=ui1 ck=ui1 out=uo0
        mode sync
        mov p, 60
        mov q, 33
        do 6 { p: dflip }
""", {"ui1": [59, 121, 180]})
ask("edges heard again after rewind", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 900
        mark ui0
        do 1 { p: }
        rewind 1
        do 1 { edge: }
        mov x, t
        do 1 { edge: get }
        sub x, t, x
        st x, [0]
        mov x, io
        st x, [1]
""", {"ui0": [100, 340, 700]}, end=4000)
ask("fork beside a stream", """
        wire in=ui1 out=uo0
        mov p, 20
        mov io, 0xA5C3
        do 16 stream { p: put }
        fork 2
        mov y, t
        claim x == 0
        st y, [0]
""")
ask("spawn keeps a line level", """
        wire out=uo0
        mov p, 30
        do 1 { p: d0 }
        spawn other
        halt
other:  mov p, 100
        do 2 { p: dflip }
""")
ask("io written after a stream failed", """
        wire in=ui1 out=uo0
        mov p, 20
        mov h, bad
        do 4 stream { p: get is0 }
        mov x, io
        mov z, 300
wait:   dec z, wait
        mov io, 5
        mov x, 1
        st x, [0]
        halt
bad:    mov x, 2
        st x, [1]
""", {"ui1": [130]}, end=4000)
ask("sync skips a bit", """
        wire in=ui1 ck=ui2 out=uo0
        mode sync
        mov p, 60
        mov q, 20
        mov io, 0b1011
        do 4 { p: get ; p: dflip }
        mov x, io
        st x, [0]
""", {"ui2": [90, 240]})

ask("get before put in one round", """
        wire in=ui1 out=uo0
        mov p, 100
        mov io, 0b0110
        do 4 { p: get ; p: put }
        mov x, io
        st x, [0]
""", high=["ui1"])
ask("claim on a word after get", """
        wire in=ui1 out=uo0
        mov p, 100
        mov h, bad
        mov io, 0b0110
        do 4 { p: get ; p: ismatch }
        mov x, 1
        st x, [0]
bad:    halt
""", high=["ui1"])
ask("time read beside a stream", """
        wire in=ui1 out=uo0
        mov p, 200
        do 2 stream { p: get }
        mov x, io
        mov y, t
        st y, [0]
        idle
        do 1 { p: d0 }
""")
ask("idle after a stream heard nothing for long", """
        wire in=ui1 ck=ui1 out=uo0
        mov p, 35000
        spawn other
        do 8 stream { rise: get }
        pull x, 1
        idle
        mov p, 100
        do 1 { p: d0 }
        mov x, 1
        st x, [0]
        halt
other:  do 2 { p: }
        push 1, x
""", end=80000)
ask("rate after a wait of 70000 clocks", """
        wire out=uo0
        mov p, 35000
        spawn other
        pull x, 1
        mov p, 100
        do 4 { p: dflip }
        halt
other:  do 2 { p: }
        push 1, x
""", end=80000)
ask("tape plays past a long silence", """
        wire in=tape0 ck=tape0 out=uo0
        mode tape
        mark ui0
        mov p, 40000
        spawn other
        do 2 { p: }
        rewind 128
        pull x, 1
        mov p, 100
        do 1 { p: d0 }
        mov x, 1
        st x, [0]
        halt
other:  mode
        do 2 { p: }
        mov p, 5000
        do 1 { p: }
        push 1, x
""", end=90000)
ask("event overdue by 80000 clocks", """
        wire out=uo0
        mov p, 40000
        mov q, 300
        spawn other
        pull x, 1
        mov p, 1
        do 1 { p: d0 ; q: d1 }
        halt
other:  do 2 { p: }
        push 1, x
""", end=140000)
ask("a long silence on tape", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 4000
        mark ui0
        do 1 { p: }
        rewind 1
        do 1 { edge: }
        mov x, t
        do 1 { edge: }
        sub x, t, x
        st x, [0]
""", {"ui0": [100, 3340]}, end=9000)
ask("open drain on an inverted wire", """
        wire out=uio0
        mode od inv_out
        mov p, 100
        do 2 { p: d0 ; p: d1 }
""")
ask("second put of a stuffed bit", """
        wire out=uo0
        mode stuff=2
        mov p, 100
        mov io, 0b0110
        do 4 { p: put ; p: putn }
""")
ask("high counts from a rise it did not see", """
        wire ck=ui1 out=uo0
        mov p, 200
        do 1 { high: d0 }
""", {"ui1": [10]})
ask("claim instruction fails while counting bits", """
        wire out=uo0
        mode stuff=3
        mov p, 100
        mov h, bad
        mov io, 3
        do 2 { p: put }
        sync
        claim x == 1
bad:    mov io, 3
        do 2 { p: put }
        do 1 { p: d0 }
""")
ask("idle before ck rises for high", """
        wire ck=ui1 out=uo0
        mov p, 200
        do 1 stream { high: }
poll:   mov x, pins             # ui2 rises at 1000
        bclr x, 10, poll
        idle
        do 1 { p: d0 }
""", {"ui2": [1000]}, end=3000)
ask("idle while high counts", """
        wire ck=ui1 out=uo0
        mov p, 1000
        do 1 stream { high: }
poll:   mov x, pins             # ui2 rises at 500
        bclr x, 10, poll
        idle
        do 1 { p: d0 }
""", {"ui1": [100], "ui2": [500]}, end=3000)
ask("idle beside an edge with a limit", """
        wire ck=ui1 out=uo0
        mode limit
        mov p, 100
        mov q, 500
        do 1 stream { edge: }
poll:   mov x, pins             # ui2 rises at 300
        bclr x, 10, poll
        idle
        do 1 { p: d0 }
""", {"ui1": [100], "ui2": [300]})
ask("idle with a stuffed bit due", """
        wire out=uo0
        mode stuff=3
        mov p, 100
        mov io, 7
        do 3 stream { p: put }
poll:   mov x, pins             # ui2 rises at 330
        bclr x, 10, poll
        idle
        do 2 { p: d0 ; p: d1 }
        mov io, 3
        do 2 { p: put }         # sends that bit first
        sync
        mov x, 1
        st x, [0]
""", {"ui2": [330]})
ask("guard with a stuffed bit due", """
        wire out=uo0
        mode stuff=3
        mov p, 100
        mov h, bad
        guard ui2 high          # rises at 350
        mov io, 7
        do 3 { p: put }
        halt
bad:    guard off
        do 2 { p: d0 ; p: d1 }
        mov io, 3
        do 2 { p: put }
""", {"ui2": [350]})
ask("limit with a stuffed bit due", """
        wire in=ui2 ck=ui1 out=uo0
        mode stuff=2 limit
        mov p, 100
        mov q, 80
        mov h, bad
        do 4 { edge: get }
        halt
bad:    do 2 { p: d0 ; p: d1 }
""", {"ui1": [50, 100]}, high=["ui2"])
ask("get in a round of a last stuffed bit", """
        wire in=ui1 out=uo0
        mode stuff=1
        mov p, 100
        mov io, 1
        do 1 { p: get ; p: put }
        mov x, io
        st x, [0]
""", {"ui1": [50, 200]})
ask("second put after a last stuffed bit", """
        wire out=uo0
        mode stuff=1
        mov p, 100
        mov io, 1
        do 1 { p: put ; p: put }
        do 2 { p: d1 ; p: d0 }
""")
ask("ismatch after a last stuffed bit", """
        wire in=ui1 out=uo0
        mode stuff=1
        mov p, 100
        mov h, bad
        mov io, 1
        do 1 { p: put ; p: ismatch }
        do 1 { p: d1 }
        halt
bad:    do 2 { p: d1 ; p: d0 }
""", {"ui1": [250]}, high=["ui1"])
ask("idle after a burst that counted", """
        wire out=uo0
        mode stuff=3
        mov p, 100
        mov io, 3
        do 2 { p: put }
        sync
        idle
        mov io, 3
        do 2 { p: put }
        do 1 { p: d0 }
""")
ask("count goes on in a next burst", """
        wire out=uo0
        mode stuff=3
        mov p, 100
        mov io, 3
        do 2 { p: put }
        sync
        mov io, 3
        do 2 { p: put }
        do 1 { p: d0 }
""")
ask("burst without bits after a wrong stuffed bit", """
        wire in=ui1 out=uo0
        mode stuff=3
        mov p, 80
        mov h, bad
        do 4 { p: get }
        halt
bad:    do 2 { p: d0 ; p: d1 }
""", {"ui1": [15]})
ask("release of an inverted net", """
        wire in=net0 out=net0
        mode inv_out
        mov p, 100
        mov h, low
        do 1 { p: dz ; p: is1 }
        sync
        mov x, 1
        st x, [0]
        halt
low:    mov x, 2
        st x, [0]
""")
ask("words nobody reads beside words to send", """
        wire in=ui1 out=uo0
        mov p, 30
        mov io, 5
        do 4 stream { p: put ; p: get }
        mov io, 3
        mov io, 9
        sync
        mov x, 1
        st x, [0]
""")
ask("mark beside a listener far behind", """
        wire in=tape0 ck=tape0
        mov p, 1000
        mark ui0
        do 1 { p: }
        spawn other
        mode tape
        rewind 1                # stays 1000 clocks behind
        pull x, 1
        rewind 1
        do 1 { edge: get }
        mov x, io               # 1 before an edge at 2500, 0 before that at 1500
        st x, [0]
        halt
other:  do 1 { p: }
        mark ui0
        push 1, x
""", {"ui0": [100, 700, 1500, 2500]}, end=6000)
ask("parity of two ones", """
        mov x, 0x0101
        par x, x, 0xFF0F
        st x, [0]
""")
# what a copy does before it ends reaches nobody
for name, act in {"push": "push 1, x", "pull": "pull x, 2", "pin": "pin uo1, low", "spawn": "spawn other",
                  "irq": "irq"}.items():
    ask(f"{name} of a wrong guess", f"""
        wire in=ui1
        mov x, 77
        push 2, x
        mov p, 300
        fork 2
        bne x, 0, wrong
        do 2 {{ p: }}
        pull y, 2
        st y, [0]
        halt
wrong:  do 1 stream {{ p: is1 }}      # fails at 300
        {act}
        halt
other:  st x, [1]
""")
ask("io written twice by rivals", """
        wire out=uo0
        mov p, 40
        fork 2
        do 4 stream { p: put }
        mov io, 5
        mov io, 3
        mov io, 9
        claim x == 0
        sync
        st x, [0]
""")
ask("clock wire of rivals", """
        wire ck=uio3 out=uo0
        mov p, 100
        fork 2
        do 2 { p: c1 ; p: c0 }
        claim x == 0
        do 1 { p: }
        st x, [0]
""")
ask("guard of a copy", """
        mov p, 100
        mov h, bad
        guard ui2 high          # rises at 500, for both
        fork 2
        do 8 { p: }
bad:    st x, [0]
""", {"ui2": [500]})
ask("fork into every slot", f"""
        fork {SLOTS}
        claim x == {SLOTS - 1}
        mov y, id
        st y, [0]
""")
ask("halt beside a stream", """
        wire in=ui1
        mov p, 30
        do 2 stream { p: get }
        halt
""")
ask("pin off", """
        pin uio3, low
        pin uio3, off
        pin uio3, high
        pin uio3, off
        pin uo2, low
        pin uo2, off
""")
ask("each net", "mov p, 60\n" + "".join(f"""
        wire in=net{i}
        pin net{i}, low
        do 1 {{ p: get }}
        pin net{i}, high
        mov x, io
        do 1 {{ p: get }}
        mov y, io
        st x, [{i}]
        st y, [{i + 4}]
""" for i in range(4)), mem=[(0, 8)])
ask("flips of an inverted wire", """
        wire out=uo0
        mode inv_out
        mov p, 50
        do 3 { p: dflip }
        mode inv_out nrzi
        mov io, 6
        do 4 { p: put }
""")
ask("isout of an inverted wire", """
        wire in=net0 out=net0
        mode inv_in inv_out
        mov p, 50
        do 2 { p: d0 ; p: isout }
        do 2 { p: d1 ; p: isout }
        mov x, 1
        st x, [0]
""")
ask("stuffing with putn", """
        wire out=uo0
        mode stuff=2
        mov p, 50
        mov io, 0b01101001
        do 8 { p: putn }
""")
ask("unstuff in a second event", """
        wire in=ui1
        mode stuff=2
        mov p, 40
        do 4 { p: ; p: get }
        mov x, io
        st x, [0]
""", {"ui1": [40, 200, 280, 360]})
ask("unstuff equal bits", """
        wire in=ui1
        mode stuff=3 same
        mov p, 50
        mov h, bad
        do 6 { p: get }
        mov x, io
        st x, [0]
        halt
bad:    mov x, 99
        st x, [0]
""", {"ui1": [175, 225, 275, 325]})
ask("burst without bits after half a stuffed round", """
        wire in=ui1 out=uo0
        mode stuff=2
        mov p, 80
        mov h, bad
        mov io, 12
        do 4 { p: put ; p: is0 }        # fails at 480, just after a stuffed bit
        halt
bad:    do 2 { p: d0 ; p: d1 }
        mov x, t
        st x, [0]
""", {"ui1": [450]})
for w in "uio0", "uio4", "net0":
    ask(f"tape of {w}", f"""
        spawn other
        wire in=tape0 ck=tape0
        mode tape
        mov p, 900
        mark {w}
        do 1 {{ p: }}
        rewind 1
        do 1 {{ edge: }}
        mov x, t
        do 1 {{ edge: get }}
        sub x, t, x
        st x, [0]
        mov x, io
        st x, [1]
        halt
other:  wire out=net0
        mov p, 150
        do 2 {{ p: d0 ; p: d1 }}
""", {w: [100, 340, 700]} if w != "net0" else {}, end=4000)
ask("rewind without a mark", """
        wire in=tape0, out=uo1
        mode tape
        mov h, bad
        rewind 1
        mov x, 1
        st x, [0]
        halt
bad:    mov x, 2
        st x, [0]
        mov p, 100
        do 2 { p: d0 get ; p: d1 }
        mov x, io
        st x, [1]
""")
ask("rewind to a lost mark", """
        spawn noise
        mark net0
        pull x, 1
        wire ck=tape1
        mode tape
        mov h, bad
        rewind 1
        mov x, 1
        st x, [0]
        halt
bad:    do 1 { edge: }
        mov x, 2
        st x, [0]
        halt
noise:  wire out=net0
        mov p, 6
        mov z, 40
flips:  do 16 { p: dflip }
        dec z, flips
        push 1, z
        wire out=net1
        mov p, 1000
        do 1 { p: d0 }
""", end=9000)
ask("tape wires without a mark", "mode tape\n mov p, 50\n" + "".join(f"""
        wire in=tape{i}
        do 1 {{ p: get }}
        mov x, io
        st x, [{i}]
""" for i in range(4)), high=["ui0", "ui1", "ui2", "ui3"])
ask("listener beside a full queue", """
        spawn reader
        wire in=tape0
        mode tape
        mov p, 40
        mov z, 40
        mark ui0
        do 1 stream { p: get }
loop:   mov x, io
        push 1, x
        dec z, loop
        idle
        halt
reader: mov p, 2000             # queue is full long before
        do 1 { p: }
        mov z, 40
next:   pull x, 1
        shl y, 1
        or y, y, x
        dec z, next
        st y, [0]
""", {"ui0": [90, 130, 250, 370, 410, 490, 690, 810, 850, 930, 1090, 1130, 1210, 1370, 1410, 1530]}, end=6000)
ask("open drain on an inverted clock", """
        wire ck=uio0
        mode od inv_ck
        mov p, 100
        do 2 { p: c1 ; p: c0 }
""")
ask("slot of a thread that was late and failed", """
        wire in=ui1
        mov h, bad
        mov p, 1
        spawn first
        mov p, 400
        do 1 { p: }
        spawn next
        halt
first:  do 2 { p: }             # overdue
        do 1 stream { p: is1 }
        mov y, 20
here:   dec y, here
        halt                    # before it notices
next:   do 1 { p: }
        mov x, stat
        st x, [0]
        halt
bad:    mov x, 99
        st x, [0]
""")
ask("ismatch in a stream", """
        wire in=ui1
        mov p, 100
        mov h, bad
        mov io, 0b1010
        do 4 stream { p: ismatch }
        mov io, 0b0110
        mov io, 0b0001
        mov io, 0b1111          # fails on its second bit
        sync
        halt
bad:    mov x, t
        st x, [0]
""", {"ui1": [50, 150, 250, 350, 550, 750, 1150, 1350]}, end=3000)
ask("io written beside a stream without bits", """
        mov p, 100
        do 2 stream { p: }
        mov io, 5
        mov io, 6
        mov x, stat
        st x, [0]
        do 1 { p: }
""")
for same in "same", "":
    ask(f"mode {same or 'without same'} between two events of a stuffed bit", f"""
        wire out=uo0
        mode stuff=2 same
        mov p, 100
        do 2 stream {{ p: put ; p: put }}
poll:   mov x, pins             # ui2 rises at 550, a stuffed 1 goes out at 500 and 600
        bclr x, 10, poll
        mode stuff=2 {same}
        sync
""", {"ui2": [550]})
ask("wire between a pending pin and a cut", """
        wire out=uo0 ck=uo2
        mov p, 50
        fork 2
        do 1 { p: d0 c0 }       # waits until one copy is left
        wire out=uo1 ck=uo3
        beq x, 1, gone
        mov y, 9
wait:   dec y, wait
        cut
gone:   jmp gone
""")
ask("pull and jal into io", """
        wire out=uo0
        mov p, 60
        mov x, 9
        push 1, x
        mov x, 6
        push 1, x
        mov io, 5
        do 4 stream { p: put }
        pull io, 1
        pull io, 1              # blocks until its first word went out
        jal io, next
next:   sync
        mov x, 1
        st x, [0]
""")
ask("do after a stream failed", """
        wire in=ui1 out=uo0
        mov p, 50
        mov h, bad
        do 1 stream { p: is1 }
        mov x, 40
here:   dec x, here
        do 1 { p: d0 }
        halt
bad:    mov x, 1
        st x, [0]
""")
ask("push before a rival ends", """
        wire in=ui1
        mov p, 300
        fork 2
        bne x, 0, wrong
        push 1, p               # blocks until 300
        mov x, 1
        st x, [0]
        halt
wrong:  do 1 { p: is1 }
""")
ask("push and pin far behind", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 300
        mark ui0
        do 1 { p: }
        rewind 1                # stays 300 clocks behind
        fork 2
        bne x, 0, wrong
        push 1, p               # once alone
        st p, [0]
        pin uo1, low            # never
        st p, [1]
        halt
wrong:  do 1 { p: is1 }
""")
for how, first in {"on tape": "mark ui0", "before any mark": "mov x, 0"}.items():
    w = "ui0" if "ui0" in first else "uio0"
    ask(f"fork {how}", f"""
        wire in=tape0 ck=tape0
        mode tape
        mov p, 100
        {first}
        do 1 {{ edge: }}
        fork 2
        mov y, t
        st y, [my]
        do 1 {{ p: }}
        mov y, t
        st y, [my+1]
""", {w: [150]}, mem=[(256, 2), (272, 2)])
ask("fork beside a slow tape", """
        wire ck=ui1 out=uo0
        spawn other
        mov p, 1500
        do 1 { p: }
        fork 2
        claim x == 1
        do 1 { p: d0 }
        halt
other:  wire in=tape0 ck=tape0
        mov p, 1000
        mark ui0
        do 1 { p: }
        mode tape
        rewind 1                # stays 1000 clocks behind
        do 1 { edge: }
        mov x, 1
        st x, [0]
""", {"ui0": [2500]}, end=5000)
ask("edges skip a last stuffed bit", """
        wire ck=ui1 out=uo0
        mode sync stuff=2 same
        mov p, 100
        mov q, 40
        mov io, 0x400F          # no bit but its last four may show
        do 4 { p: put ; p: put }
        mov x, t
        st x, [0]
""", {"ui1": [1050, 1150, 1230]}, end=3000)
ask("other wires marked far behind", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 1000
        mark ui0
        do 1 { p: }
        rewind 1                # stays 1000 clocks behind
        mark uio0               # seen after both edges of ui0 before it
        mov z, 0
next:   do 1 { edge: }
        mov x, t
        st x, [z]
        add z, 1
        bne z, 5, next
""", {"ui0": [100, 700, 900, 1200], "uio0": [500, 1500, 1900]}, end=5000)
ask("mark again far behind", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 1600
        mark ui0
        do 1 { p: }             # three edges pass
        rewind 1
        do 1 { edge: }
        mark ui0                # after its first edge
        do 1 { edge: }
        mov x, t
        do 1 { edge: }
        sub x, t, x
        st x, [0]
        rewind 1
        do 1 { edge: }
        mov x, t
        do 1 { edge: }
        sub x, t, x
        st x, [1]
""", {"ui0": [300, 700, 1200]}, end=6000)
ask("rewind by a thread in real time", """
        mark ui0
        spawn other
        mov p, 1000
        do 1 { p: }
        rewind 8
        halt
other:  wire ck=tape0
        mode tape
        do 3 { edge: }          # a third one is its first again
        mov x, t
        do 1 { edge: }
        sub x, t, x
        st x, [0]
""", {"ui0": [200, 500]}, end=3000)
ask("words on tape beside long sums", """
        wire in=tape0
        mode tape
        mov p, 20
        mov z, 7
        mark ui0
        do 4 stream { p: get }
loop:   mov x, io
        mov q, 40
here:   dec q, here             # longer than a word
        st x, [z]
        dec z, loop
        idle
""", {"ui0": [50, 90, 110, 170, 230, 250, 310, 370, 390, 410, 530, 550]}, end=3000)
ask("a failed stream ends a blocked pull", """
        wire in=ui1 ck=ui0 out=uo0
        mov h, gone
        guard ui2 high
        do 8 stream { rise: get }
        pull io, 0              # no word ever comes
        do 1 { now: d1 }
        halt
gone:   guard off
        mov p, 50
        do 1 { p: d0 }
        mov x, 7
        st x, [0]
""", {"ui2": [100]})
ask("a pull goes on after a failed stream", """
        spawn feed
        wire in=ui1 ck=ui0 out=uo0
        mov h, gone
        guard ui2 high
        do 8 stream { rise: get }
        pull x, 0
        st x, [0]
        do 1 { now: d0 }        # only this one goes to its handler
        halt
gone:   mov x, 7
        st x, [1]
        halt
feed:   mov p, 400
        do 1 { p: }
        mov y, 4660
        push 0, y
""", {"ui2": [100]})
ask("delays of over 65536 clocks in all", """
        wire out=uo0
        mov p, 40000
        do 1 stream { p: get }
        idle
        do 1 { p: d0 }          # looks overdue
        mov x, t
        st x, [0]
        mov x, stat
        st x, [1]
""")
ask("a new thread names no wire", """
        wire out=uio0
        do 1 { now: d0 }
        halt
new:    do 2 { now: d1 ; now: d0 }
        wire out=uo1
        do 1 { now: d0 }
""", asks=[(300, "start", 0, 0, "new")])
ask("pin of a lone listener", """
        wire in=tape0 ck=tape0
        mode tape
        mark ui0
        mov p, 30
        do 1 { p: }
        rewind 2
        pin uo1, low            # once play is in real time
        mov x, 7
        st x, [0]
        pin uo2, low
        st x, [1]
""", end=1500)
ask("listeners meet at pin", """
        spawn other
        spawn other
        spawn other
        mov z, 0
other:  mode tape
        mark ui0
        mov p, 30
        do 1 { p: }
        pin uo1, low
        st p, [my]
        halt
""", end=1500)
ask("two forks wait beside listeners", """
        wire in=tape0 ck=tape0
        mov h, gone
        mode tape
        mark ui0
        mov p, 100
        fork 13
        blt x, 2, more
        do 1 { p: is0 }         # false for all, and only then slots get free
gone:   halt
more:   mov y, x
        fork 4                  # two of these have one free slot
        bne x, 0, gone
        st y, [my]
        cut
        mov x, 7
        st x, [0]
""", high=("ui0",), end=1500)
ask("a host start beside forks that wait", """
        spawn other
        spawn other
        spawn other
other:  mov p, 100
        do 1 { p: }
        fork 12                 # four of these, and nobody gets enough slots
        halt
new:    mov x, 7
        st x, [0]
""", asks=[(300, "start", 0, 0, "new")])
ask("pin beside a listener that polls", """
        wire in=tape0 ck=tape0
        mode tape
        mark ui0
        mov p, 10
        spawn poll
        mov p, 30
        do 1 { p: }
        pin uo0, low
        mov x, 1
        st x, [0]
        halt
poll:   do 1 { p: }
        jmp poll
""", end=3000)
ask("spawn beside a level on its way", """
        wire in=tape0 ck=tape0 out=uo0
        mark ui0
        do 1 { now: d0 }
        mov q, 250
        do 1 { q: }
        mode tape
        rewind 1
        do 1 { now: d1 }        # goes out once play is in real time
        spawn other
        do 1 { now: d0 }
        rewind 128
        do 1 { rise: }
        halt
other:  do 1 { rise: }          # and never from here
""", {"ui0": [900]}, end=1500)
ask("flip after all guesses failed", """
        wire in=ui1 out=uo0
        mov p, 40
        mov h, gone
        do 1 { p: d1 }
        fork 2
        do 1 { p: d0 }          # never goes out
        do 1 { p: is1 }
gone:   do 1 { p: dflip }
""")
for what in "fork 2", "spawn here":
    ask(f"{what[:5].strip()} after a failed stream", f"""
        wire in=ui1
        mov p, 30
        mov h, gone
        do 1 stream {{ p: is1 }}
""" + 12 * "        mov y, 9\n" + f"""
        {what}
here:   sync
        mov y, 1
        st y, [my]
        halt
gone:   mov y, 2
        st y, [my]
""", mem=[(256, 1), (272, 1)])
ask("a spawned thread flips from its parent's level", """
        wire in=tape0 out=uo0
        mark ui0
        mov x, 40
w:      dec x, w
        mode tape
        rewind 1
        do 1 now { now: d1 }
        spawn s
        mode
        halt
s:      wire in=tape0 out=uo1
        mov h, bad
        do 1 now { now: }
        mov p, 90
        fork 2
        do 1 { p: is1 }
        halt
bad:    do 1 now { now: dflip }
        mode
        sync
        halt
""", end=900)
for at in 2060, 2079, 2080, 2081, 2100:
    ask(f"rewind at {at}, beside a 512th change", """
        mark ui0
        wire ck=ui1
        mov h, gone
        do 1 { rise: }
        rewind 8
        mov x, 1
        st x, [0]
        halt
gone:   mov x, 2
        st x, [0]
""", {"ui0": [40 + 4 * i for i in range(600)], "ui1": [at]}, end=3000)
ask("a first mark is no edge", """
        spawn other
        wire in=tape0 ck=tape0  # shows uio0, which is high
        mode tape
        do 1 { edge: }
        mov x, t
        st x, [0]
        halt
other:  mov p, 100
        do 1 { p: }
        mark ui0                # which is low
""", {"ui0": [400]})
for speed, up in itertools.product((1, 8, 32), (49, 50, 51)):
    ask(f"high for 50 clocks on tape at speed {speed}, {up} seen", f"""
        wire in=tape0 ck=tape0
        mov p, 1500
        mark ui0
        mode tape
        do 1 {{ p: }}
        rewind {speed}
        mov p, 50
        do 1 {{ fall: }}
        do 1 {{ high: }}
        mov x, 1
        st x, [0]
""", {"ui0": [200, 300, 300 + up]}, high=("ui0",), end=4000)
ask("an edge right after a last event", """
        wire in=tape0 ck=tape0
        mode tape
        mov p, 60
        mark ui0
        do 1 { rise: ; p: }
        do 1 { edge: }
        mov x, t
        st x, [0]
""", {"ui0": [100, 161, 400]})
for speed in 1, 2, 4, 8:
    ask(f"samples between edges at speed {speed}", f"""
        wire in=tape0 ck=tape0
        mode tape
        mov p, 1200
        mark ui0
        do 1 {{ p: }}
        rewind {speed}
        mov p, 30
        mov y, 0
loop:   do 1 {{ edge: ; p: get }}
        add y, 1
        st y, [0]
        jmp loop
""", {"ui0": [300 + 40 * i for i in range(20)]}, end=4000)
for speed in 2, 8:
    ask(f"levels right after an event at speed {speed}", f"""
        wire in=tape0
        mode tape
        mov p, 1500
        mark ui0
        do 1 {{ p: }}
        rewind {speed}
        mov p, 17
        mov z, 30
loop:   do 1 {{ p: }}
        do 1 now {{ now: get }}     # sees changes of this very moment
        st io, [z]
        dec z, loop
""", {"ui0": list(itertools.accumulate([40] + [1, 2, 3, 7, 12, 20, 2, 12, 5] * 7))}, end=5000, mem=[(1, 30)])
ask("rewind beside another listener", """
        wire in=tape0 ck=tape0
        mode tape
        spawn other
        mov p, 300
        mark ui0
        do 1 now { now: ; p: }
        rewind 1
        do 1 now { now: ; p: }
        halt
other:  mov p, 150
        do 1 now { now: ; p: }
        do 1 { fall: }          # there is only a rise
        mov x, 1
        st x, [0]
""", {"ui0": [100]}, end=3000)
ask("pin of a last copy on tape", """
        mark ui0
        wire in=tape0
        mov p, 40
        mov h, gone
        mode tape
        fork 2
        do 1 stream { p: is1 }  # false for both, and only then a pin may run
        pin uo1, low
        mov y, 3
        st y, [my]
        sync
        halt
gone:   mov y, 2
        st y, [my+1]
""")
ask("tape time beside words nobody reads", """
        mark ui0
        wire in=tape0
        mode tape
        do 1 stream { now: get }
""" + 20 * "        add y, 1\n" + """
        mov x, io               # a level from long ago
        st x, [0]
        idle
""", {"ui0": [250]}, end=1500)
for p in 11, 12, 13, 14:
    ask(f"idle beside bits of {p} clocks", f"""
        wire in=ui1 out=uo0
        mode stuff=5 nrzi
        mov p, {p}
        do 1 {{ now: }}
        mov io, 0xFF
        do 8 stream {{ p: put get }}
        xor y, y, 1
        xor y, y, 1
        xor y, y, 1
        xor y, y, 1
        idle                    # may meet a bit, which still counts
        mov io, 0xFF
        do 8 {{ p: put get }}
        mov x, io
        st x, [0]
""", {"ui1": [15, 30]})
for at in range(88, 92):
    ask(f"mark as a stream ends after {at}", """
        wire ck=tape1
        mode tape
        mark ui0
        mov io, 0
        do 1 stream { edge: put }       # ends at its first edge
""" + 24 * "        add y, 1\n" + """
        mark ui0
        sync
        wire ck=tape0
        do 1 { edge: }
        mov x, t
        rewind 1
        do 1 { edge: }          # same one again
        mov y, t
        st x, [0]
        st y, [1]
""", {"ui1": [at], "ui0": [at + 1, 300, 500]}, end=2500)
for n in 510, 511, 512:
    ask(f"other wires marked {n} changes behind", """
        mode tape
        mark ui0
        mov h, bad
        mov x, 800
spin:   dec x, spin             # tape time stops here
        mark uio0
        rewind 8                # nothing has overwritten this mark
        mov x, 1
        st x, [0]
        halt
bad:    mov x, 2
        st x, [0]
""", {"ui0": [100 + 4 * i for i in range(n)]}, end=3500)
ask("a late claim that fails", """
        wire in=ui1
        mov p, 20
        mov h, bad
        do 1 { now: }
        do 1 { p: is0 }
        mov y, stat             # on time so far
""" + 12 * "        add z, 1\n" + """
        do 1 { p: is1 }
        halt
bad:    mov x, stat             # sampled too late, so this claim proves little
        st x, [0]
        st y, [1]
""")
ask("dec of io after a stream failed", """
        wire in=ui1
        mov p, 20
        mov h, bad
        do 1 { now: }
        do 2 stream { p: get is0 }      # one word, then ui1 is high
        mov x, 40
spin:   dec x, spin
        dec io, on              # writes io, so it goes to its handler
on:     mov x, 1
        st x, [0]
        halt
bad:    mov x, 2
        st x, [0]
        mov x, io               # that word is still there
        st x, [1]
""", {"ui1": [70]})
for at in 57, 58, 59:
    ask(f"an edge at {at}, long after its limit", """
        wire ck=ui1
        mode limit
        mov q, 20
        mov h, bad
        do 1 { now: }
""" + 12 * "        add y, 1\n" + """
        do 1 { rise: }
        mov x, 1
        jmp out
bad:    mov x, 2
out:    st x, [0]
        mov x, t
        st x, [1]
""", {"ui1": [at]})
for q in 99, 100, 95:
    ask(f"an edge 100 clocks later on tape, limit {q}", f"""
        wire ck=tape0
        mark ui0
        mode tape
        mov p, 500
        do 1 {{ p: }}
        rewind 8
        mov q, {q}
        mov h, bad
        do 1 {{ edge: }}
        mode tape limit
        do 1 {{ edge: }}
        mov x, 1
        jmp out
bad:    mov x, 2
out:    st x, [0]
""", {"ui0": [100, 200]})
for how, text in {"wires": "wire ck=tape2 out=uio0", "mode": "mode tape inv_ck"}.items():
    ask(f"new {how} beside a stream on tape", f"""
        mode tape
        mark ui0
        wire ck=tape1 out=uio0
        do 1 stream {{ edge: dflip }}
        mov z, 40
spin:   dec z, spin
        {text}                  # another level, so an edge
        mov z, 40
more:   dec z, more
        mov x, t
        st x, [0]
""", high=("ui2",))
for more, again in {"": "", " and again": "mark uio0"}.items():
    ask(f"other wires marked while tape rests{more}", f"""
        mark ui0                # an earlier program did this
        wire in=tape0 ck=tape0 out=uo0
        mode tape
        mov x, 20
spin:   dec x, spin
        mark uio0               # high, and ui0 is low
        {again}
        do 1 {{ edge: d0 }}
        mov x, t
        st x, [0]
""", {"uio0": [500]})
for p in range(171, 177):
    ask(f"level {p} clocks after an edge, beside other wires", f"""
        wire in=tape0 ck=tape0
        mode tape
        mark ui0
        do 1 {{ rise: }}          # then ui0 stays high
        spawn other
        mov p, {p}
        mov x, 90
spin:   dec x, spin             # tape rests meanwhile
        do 1 {{ p: get }}         # in fast play, near where other wires begin
        mov x, io
        st x, [0]
        halt
other:  mode
        mov z, 50
wait:   dec z, wait
        mark uio0               # which is low
""", {"ui0": [40]}, low=("uio0",))
ask("a word on its way to a full queue", """
        spawn other
        mov x, 16
fill:   push 3, x
        dec x, fill
        mark ui0
        wire in=tape0
        mode tape
        do 1 { now: }
        mov p, 200
        do 1 stream { p: get }
        push 3, io              # tape time goes on until this word is there
        mov x, 7
        st x, [0]
        halt
other:  mov p, 1500
        do 1 { p: }
        pull x, 3
        st x, [1]
""", end=2500)

# an instruction and an event on one clock, with K for a number that moves this clock
RACES = {
    "pin on a first clock alone": """
        wire in=ui1 out=uo0
        mov p, 20
        mov q, K
        add q, 10
        do 1 { now: d0 }
        fork 2
        beq x, 1, other
        do 1 { p: d1 }          # older than pin, so gone by then
""" + 12 * "        add y, 1\n" + """
        pin uo0, low
        halt
other:  do 1 { q: ; p: is1 }
        solo
""",
    "a write of io meets a word": """
        wire in=ui1
        mov p, K
        do 1 stream { p: get }
        mov io, 5
        mov x, io
        mov y, stat
        st x, [0]
        st y, [1]
        idle
""",
    "a listener forks beside other copies": """
        spawn other
        wire in=tape0 ck=tape0
        mode tape
        mov p, K
        mark ui0
        do 1 { p: }
        add y, 1
        add y, 1
        fork 2
        do 1 { now: ; p: }
        mov x, t
        st x, [my+1]
        halt
other:  mov p, 24
        do 1 { p: }
        fork 3
""",
    "delays add up to 65536 clocks": """
        wire out=uo0
        mov p, 32768
        mov q, 32768
        add q, q, K
        do 1 stream { p: get }
        idle
        do 1 { q: d0 }
""",
    "write meets delivery": """
        wire in=ui1 out=uo0
        mov p, K
        mov io, 1
        do 1 stream { p: get put }
        mov io, 1
        sync
        mov x, stat
        st x, [0]
""",
    "halt meets an event": """
        wire out=uo0 ck=uo1
        mov p, K
        do 2 stream { p: d0 c0 ; p: dz }
        add y, 1
        add y, 1
        halt
""",
    "idle meets a failed claim": """
        wire in=ui1 out=uo0
        mov p, K
        mov h, bad
        do 1 stream { p: is1 }
        idle
        do 1 { p: d0 }
        halt
bad:    mov x, 1
        st x, [0]
""",
    "a register changes as a word comes": """
        wire in=ui1
        mov p, K
        do 1 stream { p: get }
""" + 14 * "        add y, 1\n" + """
        idle
""",
    "an instruction meets a failed claim": """
        wire in=ui1
        mov p, K
        mov h, bad
        do 1 stream { p: get is1 }
""" + 14 * "        add y, 1\n" + """
        mov x, io
        halt
bad:    mov x, 1
        st x, [0]
""",
    "a mode meets a stuffed bit": """
        wire out=uo0
        mov p, K
""" + "".join(f"""
        mode stuff=2 same       # a stuffed bit goes out at 5 and at 6 times K
        do 3 stream {{ p: put ; p: put }}
        mov x, {n}
w{n}:   dec x, w{n}
        mode stuff=2 same
        sync
""" for n in (7, 13, 21, 32, 48, 65))}


async def compare(dut, names):
    b = Bench(dut)
    await b.start()
    wrong = []
    for name in names:
        try:
            rtl, _, bad, _ = await check(b, case(name), settle=False)
        except Exception as e:
            print(f"ASK {name} stopped, {e!r}")
            traceback.print_exc()
            wrong.append(name)
            continue
        print(f"ASK {name} {'differs' if bad or rtl.off else 'agrees'}")
        if bad or rtl.off:
            wrong.append(name)
            trace = {OUT[w]: [(k - rtl.zero, v) for k, v in t[:40]] for w, t in rtl.trace.items()}
            print(f"ASK    rtl {rtl.status} mem {[f'{v:x}' for v in rtl.mem.values()]}")
            print(f"ASK    rtl {trace} queues {rtl.queues}")
            for x in bad + rtl.off:
                print(f"ASK    {x}")
    return wrong


@cocotb.test()
async def answers(dut):
    wrong = await compare(dut, list(ASKS))
    assert not wrong, f"{len(wrong)} of {len(ASKS)} differ, {', '.join(wrong)}"


@cocotb.test()
async def races(dut):
    """an instruction meets an event on every clock around it"""
    b = Bench(dut)
    await b.start()
    late = set()
    for name, text in RACES.items():
        for k in range(4, 40):
            ask(name, text.replace("K", str(k)))
            c = case(name)
            rtl = await on_rtl(b, c)
            off = replay(rtl, c)[1]
            assert not off, f"{name} {k}, {off}"
            late.add((name, rtl.status["late"] & 1))
    assert ("write meets delivery", 1) in late, "no word was lost, so late was not checked"


@cocotb.test()
async def first_delay(dut):
    """a thread started by a host counts from its start"""
    prog = asm.assemble("""
a:      mov p, 50000
        do 1 { now: ; p: }
        halt
b:      wire out=uo0
        mov p, 1000
        do 1 { p: d0 }
        halt
""")
    b = Bench(dut)
    await b.start()
    await b.reset(0, 0xFF)
    b.load(prog)
    await b.c.frame(6, words=[prog.labels["a"]])
    await b.c.cycles(1000)
    await b.c.frame(6, words=[prog.labels["b"]])
    await b.c.cycles(2000)
    falls = [k for k, _ in b.trace.get(8, [])]
    born = [k + 1 for k, kind, *_ in b.asked if kind == "start"]
    assert falls == [born[1] + 1001], f"{falls} after a start at {born}"


@cocotb.test()
async def host_queue(dut):
    """status bits of a queue, and a word pushed to a full one"""
    b = Bench(dut)
    await b.start()
    await b.reset(0, 0xFF)
    seen = [(await b.c.status())["queues"]]
    for words in [0], range(1, 16), [16, 17]:
        await b.c.push(3, list(words))
        seen.append((await b.c.status())["queues"])
    got = await b.c.pull(3, 17)
    seen.append((await b.c.status())["queues"])
    print(f"ASK queue 3 status {[f'{x:x}' for x in seen]}, words {got}")
    assert seen == [0xFF00, 0xFF08, 0xF708, 0xF708, 0xFF00]
    assert got == [*range(16), None]


def mistakes(rtl, case, kind):
    return judge(rtl, case, kind, more=())[1] + replay(rtl, case, kind)[1]


def programs():
    """questions about limits, which edges of random programs seldom meet, and then these"""
    for name in ASKS:
        if "limit" in name:
            yield name, case(name)
    for seed in itertools.count():
        for profile in fuzz.PROFILES:
            c = fuzz.case(seed, profile, 0)
            c.prog.data = {k: 0 for k in range(c.mem[0][1])}
            yield f"{profile} {seed} 0", c


@cocotb.test()
async def planted(dut):
    """these programs notice every wrong model"""
    b = Bench(dut)
    await b.start()
    left = {name: plants.planted(name) for name in plants.PLANTS}
    began = time.time()
    for title, c in programs():
        if not left or time.time() - began > 400:
            break
        rtl = await on_rtl(b, c)
        if mistakes(rtl, c, Model):
            continue            # its timing decides too much
        for name in list(left):
            bad = mistakes(rtl, c, left[name])
            if bad:
                print(f"PLANT {name}, {title}, {bad[0]}")
                del left[name]
    assert not left, f"not noticed, {', '.join(left)}"
