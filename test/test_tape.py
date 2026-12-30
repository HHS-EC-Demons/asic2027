# SPDX-License-Identifier: Apache-2.0

import itertools
import random

import cocotb
from cocotb.utils import get_sim_time

import uart
from chip import CLK_PS, GATES, asm, fresh
from compare import Bench, Case, on_rtl, replay


def lasted(word):
    """clocks a level lasted before this change"""
    return (word & 0x7FF) << (6 if word & 0x800 else 0)


@cocotb.test()
async def trace_for_host(dut):
    c = await fresh(dut)
    await c.run("trace")
    waits = [7, 1, 2, 300, 2047, 5000, 90000, 3]
    lv = 0xF
    want = []
    for i, n in enumerate(waits):
        lv ^= 1 << (i % 4)
        c.set_ui(i % 4, (lv >> (i % 4)) & 1)
        want.append(lv)
        await c.cycles(n)
    await c.cycles(20)
    got = await c.read(0x201, len(waits))
    assert [w >> 12 for w in got] == want
    for w, n in zip(got[1:], waits):
        assert n - 64 < lasted(w) <= n if n > 2047 else lasted(w) == n
    assert (await c.tape()) == {"head": len(waits) + 1, "ok": 1, "live": 1, "lost": 0}


@cocotb.test()
@cocotb.parametrize(baud=[115200, 921600], flip=[0, 1])
async def uart_late_guess(dut, baud, flip):
    c = await fresh(dut)
    c.set_ui(0, 1 ^ flip)
    await c.run("uart_late")
    data = list(b"hello late chip")
    await uart.send(lambda v: c.set_ui(0, v ^ flip), data, baud)
    got = await c.drain(1, len(data) + 2)
    assert got[0] == flip and got[1] == {115200: 260, 921600: 32}[baud]
    assert got[2:] == data
    s = await c.status()
    assert bin(s["alive"]).count("1") == 2 and s["late"] == 0
    assert (await c.tape())["live"] == 1


@cocotb.test()
async def uart_late_few_letters(dut):
    """a uart rests high, so few letters are enough on an upside down wire"""
    for baud, half, data in (230400, 130, b"csg"), (115200, 260, b"advto"), (115200, 260, b"gklafstf"):
        c = await fresh(dut)
        c.set_ui(0, 0)
        await c.run("uart_late")
        await c.cycles(500)
        await uart.send(lambda v: c.set_ui(0, 1 - v), list(data), baud)
        assert await c.drain(1, len(data) + 2) == [1, half, *data]


@cocotb.test()
async def time_of_edges(dut):
    """times are exact live and in play, but a silence above 2047 clocks keeps a multiple of 64"""
    c = await fresh(dut)
    waits = [37, 1200, 2047, 5000, 90, 3000]
    listen = f"""
        mov z, {len(waits) + 1}
here:   do 1 {{ edge: }}
        mov x, t
        push 1, x
        dec z, here
"""
    await c.load(asm.assemble("wire ck=tape0\n mode tape\n mark ui0\n" + listen + "rewind 1\n"
                              + listen.replace("here", "there") + "halt\n"))
    await c.go(0)
    for n in [*waits, 0]:
        c.set_ui(0, ~c.ui & 1)
        await c.cycles(n)
    t = await c.drain(1, 2 * len(waits) + 2)
    gaps = [b - a & 0xFFFF for a, b in zip(t, t[1:])]
    assert gaps[:len(waits)] == waits
    assert gaps[len(waits) + 1:] == [n if n < 2048 else n & ~63 for n in waits]


@cocotb.test()
async def marks_in_silence(dut):
    """play starts at the clock of a mark, whether it is a first one or falls in a long silence"""
    # play starts at mark, and tape1 changes 500 clocks after tape0
    text = """
        wire ck=ui0
        {first}
        mov p, {delay}
        do 1 {{ edge: }}
        do 1 {{ p: }}
        mark ui0
        do 1 {{ edge: }}
        do 1 {{ p: }}
        wire ck=tape1
        mode tape
        rewind 1
        do 1 {{ now: }}
        mov x, t
        do 1 {{ edge: }}
        sub x, t, x
        push 1, x
        halt
"""

    async def gap(delay, wait, first="mark ui0"):
        """clocks on tape from that mark to an edge on tape1"""
        c = await fresh(dut)
        await c.load(asm.assemble(text.format(delay=delay, first=first)))
        await c.go(0)
        for wire, n in (0, wait), (0, 500), (1, delay + 1500):
            c.set_ui(wire, ~c.ui >> wire & 1)
            await c.cycles(n)
        return (await c.pull(1))[0]

    late = 1500 + 500 - 1000 - await gap(1000, 1500)   # a mark comes this long after its delay
    assert 0 < late < 20
    assert await gap(1000, 1500, "mov x, 0") == 999 - late, "a first mark is one clock late"
    for delay, wait in (2100, 2200), (2100, 2175), (2130, 2175), (2150, 2175), (4000, 5000):
        kept = max(0, (wait & ~63) - delay - late)
        assert await gap(delay, wait) == kept + 500, f"mark after {delay}, edge after {wait}"


@cocotb.test()
@cocotb.parametrize(speed=[2, 8, 128])
async def times_into_real_time(dut, speed):
    """times stay exact as play reaches real time"""
    c = await fresh(dut)
    listen = "here{0}: do 1 {{ edge: }}\n mov x, t\n push 1, x\n dec z, here{0}\n"
    await c.load(asm.assemble("wire ck=tape0\n mode tape\n mark ui0\n mov z, 3\n" + listen.format(1)
                              + f"rewind {speed}\n mov z, 6\n" + listen.format(2) + "halt\n"))
    await c.go(0)
    waits = [37, 1200, 4000, 500, 90]
    for n in [*waits, 0]:
        c.set_ui(0, ~c.ui & 1)
        await c.cycles(n)
    t = (await c.drain(1, 9))[3:]
    gaps = [b - a & 0xFFFF for a, b in zip(t, t[1:])]
    # an edge right before play catches up may be up to one step late
    assert gaps[0] == 37 and gaps[1] + gaps[2] == 5200 and 0 <= gaps[1] - 1200 <= speed and gaps[3:] == [500, 90], gaps


@cocotb.test()
@cocotb.parametrize(behind=[511, 512])
async def too_far_behind(dut, behind):
    """a listener 511 changes behind hears each one, one more sets a flag for good and puts play back to real time"""
    c = await fresh(dut)
    await c.write(20, [0, 0])
    await c.push(2, [0] * 16)
    await c.load(asm.assemble("""
        wire ck=tape0
        mode tape
        mark ui0
        do 1 { edge: }
        mov y, 0
        mov z, t
        push 2, y               # queue 2 is full, so this waits, and play stands still
here:   do 1 { edge: }
        add y, 1
        sub x, t, z
        st y, [20]
        st x, [21]              # clocks since a first change
        jmp here
"""))
    await c.go(0)
    gaps = [40 + i * 7 % 23 for i in range(behind + 1)]
    for n in gaps:
        c.set_ui(0, ~c.ui & 1)
        await c.cycles(n)
    lost = int(behind > 511)
    assert (await c.tape())["lost"] == lost
    await c.pull(2)
    await c.cycles(15000)
    heard, at = await c.read(20, 2)
    tape = await c.tape()
    assert tape["live"] == 1 and tape["lost"] == lost
    if not lost:
        assert (heard, at) == (behind, sum(gaps[:-1]))
    seen = []
    for n in 200, 300, 5, 300:      # last one comes while our listener is still busy
        c.set_ui(0, ~c.ui & 1)
        at = int(get_sim_time("ps")) // CLK_PS
        await c.cycles(n)
        if n > 5:
            heard += 1 + (len(seen) == 2)
            got, clocks = await c.read(20, 2)
            assert got == heard
            seen.append(at - clocks & 0xFFFF)
    assert len(set(seen)) == 1 and (await c.tape())["lost"] == lost, seen


@cocotb.test()
async def past_a_first_mark(dut):
    """our tape goes round after 512 changes, and one written over our first mark plays as an edge like all others"""
    c = await fresh(dut)
    await c.load(asm.assemble("""
        wire ck=tape0
        mode tape
        mark ui0
        mov z, 505
far:    do 1 { edge: }
        dec z, far
        mark ui0
        mov z, 14
near:   do 1 { edge: }
        dec z, near
        rewind 8
        do 1 { now: }
        mov z, 14
again:  do 1 { edge: }
        mov x, t
        push 1, x
        dec z, again
        halt
"""))
    await c.go(0)
    gaps = [50 + i * 11 % 37 for i in range(505 + 14)]
    for n in gaps:
        c.set_ui(0, ~c.ui & 1)
        await c.cycles(n)
    times = await c.drain(1, 14)
    assert [(b - a) & 0xFFFF for a, b in zip(times, times[1:])] == gaps[505:-1]


@cocotb.test()
async def data_from_before_an_edge(dut):
    """data which moves together with its clock counts as it was before, also one clock after an event, in real time and in play"""
    c = await fresh(dut)
    await c.load(asm.assemble("""
        wire in=tape1 ck=tape0
        mode tape
        mark ui0
        mov z, 60
once:   do 1 { edge: get }
        st io, [z+64]
        dec z, once
        rewind 8
        mov z, 60
again:  do 1 { edge: get }
        st io, [z+128]
        dec z, again
        halt
"""))
    await c.go(0)
    r = random.Random(1)
    sent = [r.getrandbits(1) for _ in range(61)]
    c.set_ui(1, sent[0])
    await c.cycles(50)
    for bit in sent[1:]:
        c.set_ui(0, ~c.ui & 1)
        c.set_ui(1, bit)
        await c.cycles(r.choice([1, 2, 9, 60]))
    await c.cycles(3000)
    assert (await c.status())["alive"] == 0
    for at in 64, 128:
        assert (await c.read(at + 1, 60))[::-1] == sent[:-1]


@cocotb.test(skip=GATES)
@cocotb.parametrize(speed=[2, 8])
async def levels_in_play(dut, speed):
    """a burst right behind another sees changes of this very moment, as a model with our chip's own steps says"""
    b = Bench(dut)
    await b.start()
    prog = asm.assemble(f"""
        wire in=tape0
        mode tape
        mov p, 1500
        mark ui0
        do 1 {{ p: }}
        rewind {speed}
        mov p, 17
        mov z, 30
loop:   do 1 {{ p: }}
        do 1 now {{ now: get }}
        st io, [z]
        dec z, loop
        halt
""")
    edges = itertools.accumulate([40] + [1, 2, 3, 7, 12, 20, 2, 12, 5] * 7)
    case = Case(prog, [(k, 8, i + 1 & 1) for i, k in enumerate(edges)], end=5000, mem=[(1, 30)])
    rtl = await on_rtl(b, case)
    assert 8 < sum(rtl.mem.values()) < 22
    off = replay(rtl, case)[1]
    assert not off, off[:3]
