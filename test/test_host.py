# SPDX-License-Identifier: Apache-2.0
"""what a host reads, clears and loads beside running threads, and how threads share clocks"""

from collections import Counter

import cocotb
from cocotb.triggers import RisingEdge

from chip import GATES, asm, fresh


async def chip(dut, text):
    c = await fresh(dut)
    await c.load(asm.assemble(text))
    await c.go(0)
    return c


@cocotb.test()
async def registers(dut):
    """each register of each thread, also right after a queue that gave nothing"""
    c = await chip(dut, """
        mov x, 0x1234
        mov y, 0x2345
        mov z, 0x3456
        mov p, 0x4567
        mov q, 0x5678
        mov io, 0x6789
        add x, id, x
here:   jmp here
there:  jmp there
""")
    await c.go(0)
    await c.go(0)
    await c.go(8)
    assert [(await c.reg(tid, 13))[0] for tid in range(4)] == [7, 7, 7, 8]
    for tid in range(3):
        assert await c.pull(5) == [None]
        assert await c.reg(tid, 0, 6) == [0x1234 + tid, 0x2345, 0x3456, 0x4567, 0x5678, 0x6789]
        assert await c.reg(tid, 11) == [tid]
    for none in range(asm.SLOTS, 16):           # a slot which does not exist reads as slot 0
        assert await c.reg(none, 0, 6) == await c.reg(0, 0, 6)


@cocotb.test(skip=GATES)
async def memory_delays(dut):
    """all three memories get a delay setting of 1, as their maker wants, and their model would work with 0 too"""
    await fresh(dut)
    core = dut.user_project.u_core
    for memory in core.u_imem, core.u_dmem, core.u_tape.u_mem:
        assert memory.ram.A_DLY.value == 1


@cocotb.test()
async def irq_until_read(dut):
    c = await fresh(dut)
    await c.load(asm.assemble("irq\n halt\n"))
    assert c.uo(6) == 0
    await c.go(0)
    assert c.uo(6) == 1
    await c.frame(8, read=4)        # ends before irq
    assert c.uo(6) == 1
    assert (await c.frame(8, read=5))[4] == 1
    assert c.uo(6) == 0
    assert (await c.status())["irq"] == 0


@cocotb.test()
async def irq_beside_a_read(dut):
    """an irq on any clock of a status read shows up in this read or in a next one"""
    c = await fresh(dut)
    await c.load(asm.assemble("""
        wire ck=ui1
again:  do 1 { rise: }
        sync
        irq
        jmp again
"""))
    await c.go(0)

    async def later(k):
        await c.cycles(k)
        c.set_ui(1, 1)

    for k in range(790, 910):
        c.set_ui(1, 0)
        await c.cycles(20)
        edge = cocotb.start_soon(later(k))
        first = (await c.frame(8, read=5))[4]
        await edge
        assert first + (await c.frame(8, read=5))[4] == 1, k


@cocotb.test(skip=GATES)
async def fair_turns(dut):
    """all busy threads get equal turns, and one alone gets a turn every 3 clocks"""
    core, size = dut.user_project.u_core, asm.SLOTS
    c = await chip(dut, f"fork {size}\nloop: add y, 1\n jmp loop\n")
    for mask, each in ((0, 480 / size), (0xFFFE, 160)):
        await c.stop(mask)
        turns = Counter()
        for _ in range(480):
            await RisingEdge(dut.clk)
            if int(core.x_live.value):
                turns[int(core.x_tid.value)] += 1
        left = {t for t in range(size) if not mask >> t & 1}
        assert turns.keys() == left and all(abs(n - each) < 1 for n in turns.values()), turns


@cocotb.test()
async def fork_time(dut):
    """a lone thread goes on 10 clocks after its fork, and its copy 3 clocks later"""
    c = await chip(dut, "mov y, now\n fork 2\n sub y, now, y\n st y, [my]\n halt\n")
    assert [(await c.read(256 + 16 * i))[0] for i in range(2)] == [3 + 10, 3 + 13]


@cocotb.test()
async def load_beside_a_thread(dut):
    """a host loads code and reads registers while a thread checks its own sums"""
    c = await chip(dut, """
        mov x, 0
        mov y, 0
loop:   add x, 1
        add y, 1
        sub z, x, y
        bne z, 0, bad
        jmp loop
bad:    push 1, x
        halt
""")
    other = asm.assemble("add x, 7\n" * 60 + "halt\n")
    for at in 100, 300:
        await c.load(other, at)
        await c.reg(0, 0, 40)
    await c.go(100)
    assert await c.pull(1) == [None], "a sum went wrong"
    assert (await c.status())["alive"] == 1


@cocotb.test()
async def tape_runs_over(dut):
    """a marked moment lasts 510 changes, and a listener 511 behind still has them all"""
    c = await chip(dut, "mode tape\n mark ui0\nhere: jmp here\n")
    for i in range(512):
        if i > 509:
            assert await c.tape() == {"head": i + 1 & 511, "ok": int(i == 510), "live": 0, "lost": 0}
        c.set_ui(0, i & 1)
        await c.cycles(4)
    assert await c.tape() == {"head": 1, "ok": 0, "live": 0, "lost": 1}


@cocotb.test()
async def marks(dut):
    """a new mark adds a word only if it changes which wires are recorded"""
    c = await chip(dut, "mark ui0\n pull x, 0\n mark ui0\n pull x, 0\n mark uio0\n halt\n")
    heads = [(await c.tape())["head"]]
    for flips in 3, 1:
        for _ in range(flips):
            c.set_ui(0, ~c.ui & 1)
            await c.cycles(9)
        heads.append((await c.tape())["head"])
        await c.push(0, [0])
        await c.cycles(40)
        heads.append((await c.tape())["head"])
    assert heads == [1, 4, 4, 5, 6]


def text(name):
    return PROGRAMS[name].replace("SLOTS", str(asm.SLOTS))


PROGRAMS = {
    # leaves something in all a host can read
    "mess": """
        mov x, 0x1111
        mov y, 0x2222
        mov z, 0x3333
        mov q, 0x4444
        mark ui0
        irq
        push 3, x
        mode stuff=3 same
        do 2 { p: }             # overdue, so late is set
        mov p, 0x5555
        fork SLOTS
        mov io, 0x6666
        do 16 stream { p: put }
        mov io, 0x7777          # waits, since a first word is still going out
here:   jmp here
""",
    # one leaves levels, a word and a guard behind, and one checks for these
    "used": """
        jmp old
        wire in=ui1 out=net0
        mov p, 40
        mov h, bad
        mov io, 9               # blocks on a word left there
        do 1 { p: isflip }      # ui1 is high, and no get came before
        do 1 { p: dflip }       # from low to high
        wire in=net0
        do 1 { p: is1 }
        push 1, p
        halt
bad:    mov x, 99
        push 1, x
        halt
old:    wire in=ui1 out=net0
        mov y, 0x123
        mov z, 0x456
        mov p, 40
        mov q, 7
        do 1 { p: d1 get }
        mov io, 5
        guard ui1 high
        push 1, id
        halt
keep:   push 1, x
        push 1, y
        push 1, z
        push 1, p
        push 1, q
        halt
""",
    # one of three counters, and all ways to wait
    "waits": """
        jmp count
        pull x, 0               # an empty queue
        jmp fill                # a full one
        mov x, io               # no word comes
        jmp twice               # no burst takes a first word
        jmp rivals              # both stay
        do 1 { rise: }          # no edge comes
fill:   push 1, x
        jmp fill
twice:  mov io, x
        jmp twice
rivals: fork 2
        solo
count:  pull z, 2
        mov y, now
loop:   dec z, loop
        sub x, now, y
        push 3, x
        jmp count
"""}


@cocotb.test()
async def reset_in_mid_program(dut):
    """a reset clears all a host can read, whatever ran before"""
    c = await fresh(dut, worn=False)
    for again in range(2):
        assert await c.frame(8, read=7) == [0, 0, 0, 0xFF00, 0, 0x2027, 0x400]
        for tid in range(asm.SLOTS):
            assert await c.reg(tid, 0, 7) + await c.reg(tid, 11, 3) == [0] * 7 + [tid, 16, 0], tid
        await c.load(asm.assemble(text("mess")))
        await c.go(0)
        for _ in range(3):
            c.set_ui(0, ~c.ui & 1)
            await c.cycles(20)
        alive, solo, late, queues, irq, _, tape = await c.frame(8, read=7)
        assert (alive, solo, queues, irq) == ((1 << asm.SLOTS) - 1, 0, 0xFF08, 1) and late & 1 and tape & 0x200
        assert (await c.reg(0, 5))[0] == 0x7777 and (await c.reg(0, 12))[0] & 3 == 1
        assert all(await c.reg(0, 6) + await c.reg(0, 13))
        c.set_ui(5, 0)
        await c.cycles(c.half)
        await c.bits(0x80, 8)
        await c.bits(0, 7)
        await c.cycles(c.half)
        assert c.uo(7)                  # a read stops while our chip answers 1
        dut.rst_n.value = 0
        await c.cycles(3)
        assert (int(dut.uo_out.value), int(dut.uio_oe.value)) == (0x3F, 0)  # miso and irq low, others at rest
        c.set_ui(5, 1)
        dut.rst_n.value = 1
        await c.cycles(10)


@cocotb.test()
async def start_beside_busy_threads(dut):
    c = await chip(dut, f"""
        fork {asm.SLOTS - 2}
loop:   add y, 1
        jmp loop
        push 1, id
        halt
""")
    for _ in range(2):
        await c.go(3)
        assert await c.pull(1) == [asm.SLOTS - 2]


@cocotb.test()
async def stop_beside_a_fork(dut):
    """a stop ends copies on any clock of a fork, also those not complete yet"""
    c = await fresh(dut)
    await c.load(asm.assemble(f"wire ck=ui1\n do 1 {{ rise: }}\n fork {asm.SLOTS}\nhere: jmp here\n"))
    for k in range(165, 197):       # a stop acts about 196 clocks after its frame starts
        c.set_ui(1, 0)
        await c.go(0)
        stop = cocotb.start_soon(c.stop())
        await c.cycles(k)
        c.set_ui(1, 1)
        await stop
        await c.cycles(60)
        assert await c.frame(8, read=1) == [0], f"edge {k} clocks after a frame starts"


@cocotb.test()
async def used_slot(dut):
    """a thread finds only y, z, p, q and h of one that had its slot before"""
    c = await chip(dut, text("used"))
    assert await c.pull(1) == [0]
    await c.go(1)
    assert await c.pull(1) == [40]
    await c.go(asm.assemble(text("used")).labels["keep"])
    assert await c.pull(1, 5) == [0, 0x123, 0x456, 40, 7]


@cocotb.test()
async def blocked_threads(dut):
    """threads that wait take no turns from three that count"""
    c = await chip(dut, text("waits"))
    for pc in 0, 0, 1, 2, 3, 4, 5, 6:
        await c.go(pc)
    for q in 0, 1:
        await c.push(2, [1000] * 3)
        await c.reg(q, 0)           # a last queue number stays on wires inside
        await c.cycles(3500)
        for took in await c.pull(3, 3):
            assert 3003 <= took < 3010      # 1001 instructions, each after 3 clocks


@cocotb.test()
async def event_without_a_trigger(dut):
    """our assembler writes no first event without a trigger, and one from elsewhere fires at once"""
    c = await fresh(dut)
    prog = asm.assemble("""
        wire out=uo0
        mov p, 2000
        do 1 { now: d0 }
        do 1 { p: d1 }
here:   jmp here
""")
    for trigger, level in (2, 0), (0, 1):
        prog.code[3] = prog.code[3] & ~(7 << 21) | trigger << 21
        await c.load(prog)
        await c.go(0)
        await c.cycles(500)
        assert c.uo(0) == level
        await c.stop()


@cocotb.test()
async def frames_cut_short(dut):
    """a host may end a frame anywhere, half a word changes nothing, and a pulled word is gone once it began"""
    c = await fresh(dut)

    async def cut(frame, n):
        c.set_ui(5, 0)
        await c.cycles(4)
        await c.bits(frame >> 40 - n, n)
        c.set_ui(5, 1)
        await c.cycles(8)

    await c.write(5, [0x1234])
    for n in 1, 7, 8, 9, 23, 24, 25, 39, 40:
        await cut(0x200005FFFF, n)
        assert await c.read(5) == [0x1234 if n < 40 else 0xFFFF], n
    await c.push(0, [1, 2, 3])
    for n, word in (8, 1), (9, 3):
        await cut(0x5000000000, n)
        assert await c.pull(0) == [word], n


@cocotb.test()
async def many_tape_words(dut):
    """a host writes tape words in one frame and reads these back"""
    c = await fresh(dut)
    words = [i * 40503 & 0xFFFF for i in range(1, 25)]
    for at in 0x200, 0x3E8:
        await c.write(at, words)
        assert await c.read(at, len(words)) == words


@cocotb.test()
async def tape_without_a_free_clock(dut):
    """while a wire changes on every clock a host reads a right word or none, and a word it writes goes in or nowhere"""
    c = await fresh(dut)
    c.half = 4      # clocks below count on this
    await c.load(asm.assemble("mark ui0\n halt\n"))
    await c.go(0)
    await c.write(0, [0x1234])

    async def shake(n):
        for _ in range(n):
            c.set_ui(0, ~c.ui & 1)
            await c.cycles(1)

    await shake(1024)       # from now on each address always gets one level, one clock after its last change
    want = await c.read(0x205, 3)
    for n in range(196, 260, 4):                        # a word begins after 200 clocks and has 40 to find a free one
        shaking = cocotb.start_soon(shake(n))
        assert await c.read(0x205, 3) == [want[0] if n <= 240 else None] + want[1:], n
        await shaking
    for n, word in (190, 0xBEEF), (2000, want[0]):      # ends before a next command, or after it
        shaking = cocotb.start_soon(shake(n))
        await c.write(0x205, [0xBEEF])
        await c.status()
        await shaking
        assert await c.read(0x205) == [word]
        assert await c.read(0) == [0x1234]


@cocotb.test()
async def tape_read_cut_short(dut):
    """a tape read which a host gives up before its answer leaves nothing behind for a next frame"""
    c = await fresh(dut)
    await c.load(asm.assemble("mark ui0\n halt\n"))
    await c.go(0)
    await c.write(0, [0x1234])
    await c.load(asm.assemble("loop: ld x, [99]\n" + "ld y, [98]\n" * 60 + "jmp loop\n"))
    for _ in range(asm.SLOTS):      # so a word of memory comes late too
        await c.go(0)
    alive = (await c.status())["alive"]
    assert alive == (1 << asm.SLOTS) - 1

    async def shake():              # leaves tape no free clock
        while True:
            c.set_ui(0, ~c.ui & 1)
            await c.cycles(1)

    shaking = cocotb.start_soon(shake())
    await c.cycles(1024)
    for c.half in 2, 3, 4:
        for n in range(25, 30):
            for rest in range(4, 10):
                c.set_ui(5, 0)
                await c.cycles(c.half)
                await c.bits(0x30020500 >> 32 - n, n)
                c.set_ui(5, 1)
                await c.cycles(rest)
                got = await c.status()
                assert (got["alive"], got["version"]) == (alive, 0x2027), (c.half, n, rest)
    shaking.cancel()


@cocotb.test()
async def start_without_a_slot(dut):
    """a start with no free slot stays pending, and any command but status drops it"""
    size = asm.SLOTS
    c = await fresh(dut)
    await c.load(asm.assemble("""
loop:   jmp loop
brief:  mov p, 4000
        do 1 { now: }
        do 1 { p: }
        halt
late:   push 1, id
        halt
"""))
    for _ in range(size - 1):
        await c.go(0)
    for drops in False, True:
        await c.go(1)
        await c.go(5)
        assert (await c.status())["alive"] == (1 << size) - 1
        if drops:
            await c.reg(0, 0)
        await c.cycles(4000)
        assert await c.pull(1) == [None if drops else size - 1]


@cocotb.test()
async def busy_memory(dut):
    """no word of a host gets lost or goes elsewhere while threads use memory on nearly every clock"""
    c = await fresh(dut)
    want = [100 + i for i in range(24)]
    await c.write(0, want)
    await c.load(asm.assemble("loop: ld x, [99]\n" + "ld y, [98]\n" * 60 + "jmp loop\n"))
    for _ in range(asm.SLOTS):
        await c.go(0)
    for _ in range(5):
        assert await c.read(0, 24) == want
    await c.push(1, want[:16])
    assert await c.pull(1, 17) == want[:16] + [None]
    # a next command follows each word at once
    for i, w in enumerate(want):
        await c.write(24 + i, [w])
        await c.push(1, [w])
        assert await c.pull(2) == [None]
        await c.write(48 + i, [w])
        assert await c.pull(1) == [w], i
    assert await c.read(0, 72) == 3 * want
