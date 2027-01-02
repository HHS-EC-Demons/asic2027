# SPDX-License-Identifier: Apache-2.0
"""first use of registers which nothing but our reset has set"""

import cocotb

from chip import asm, fresh


async def again(c):
    """one more reset, which leaves both memories as they are"""
    c.dut.rst_n.value = 0
    await c.cycles(5)
    c.dut.rst_n.value = 1


@cocotb.test()
async def frame_begun_in_a_reset(dut):
    """sck counts as low until our reset ends, so one high all along gives a first bit"""
    c = await fresh(dut)
    c.half = 4      # clocks below count on this
    c.set_ui(5, 0)
    c.set_ui(6, 1)
    c.set_ui(7, 1)
    await c.cycles(4)
    await again(c)
    await c.cycles(c.half)
    c.set_ui(7, 0)
    await c.bits(0, 7)      # with that first one, command 8
    got = [await c.bits(0, 24) for _ in range(6)]
    c.set_ui(5, 1)
    assert got == [1 << 16 | v for v in (0, 0, 0, 0xFF00, 0, 0x2027)]


@cocotb.test()
async def first_read_without_an_answer(dut):
    """a wire which changes on every clock leaves none free for a host, and a first read then gives 0 and no flag"""
    c = await fresh(dut)
    await c.load(asm.assemble("mark ui0\n halt\n"))
    await c.write(0, [0xFFFF])
    c.set_ui(5, 0)
    for value, n in (0x30, 8), (0, 16), (0, 9):     # a frame cut in a word of ones leaves some in our port
        await c.bits(value, n)
    await again(c)
    c.set_ui(5, 1)
    await c.cycles(c.half)
    await c.go(0)

    async def shake():
        for _ in range(500):
            c.set_ui(0, ~c.ui & 1)
            await c.cycles(1)

    shaking = cocotb.start_soon(shake())
    assert await c.read(0x205) == [None]
    await shaking


@cocotb.test()
async def first_word_on_tape(dut):
    """a first mark writes four levels and clocks since our reset"""
    c = await fresh(dut)
    await c.load(asm.assemble("mark ui0\n mov y, now\n push 1, y\n halt\n"))
    await again(c)
    await c.go(0)
    [now] = await c.pull(1, 1)
    # our next instruction reads a time one clock later
    assert await c.read(0x200) == [0xF000 | now - 1]


@cocotb.test()
async def first_forks(dut):
    """held up forks go round from a last parent, and from thread 0 if nobody has forked yet"""
    c = await fresh(dut)
    c.half = 4      # clocks below count on this
    await c.load(asm.assemble("""
        mov y, id
        wire ck=uio0
        do 1 { rise: }
        fork 2
        beq x, 0, end
        push 1, y               # goes on once its parent has gone
end:    halt
here:   jmp here
"""))
    later = []
    for k in range(180, 200):   # a start acts about 190 clocks after its frame begins
        c.set_uio(0, 0)
        await again(c)
        await c.go(0)
        await c.go(0)
        third = cocotb.start_soon(c.go(7))
        await c.cycles(k)
        c.set_uio(0, 1)
        await third
        order = await c.pull(1, 2)
        assert sorted(order) == [0, 1], k
        if order == [1, 0]:
            later.append(k)
    assert later == [189, 190]  # a start on this clock holds up both


@cocotb.test()
async def time_in_an_unused_slot(dut):
    """a slot nobody has used counts real time from our reset on, and stops at 65534 clocks like any other"""
    c = await fresh(dut)
    for clocks in 10, 66000:
        await again(c)
        await c.cycles(clocks)
        t, now, later = [(await c.reg(asm.SLOTS - 1, n))[0] for n in (6, 14, 14)]
        # t was read as long before now as later was after
        assert t == (0 if clocks < 65534 else 2 * now - later - 65534 & 0xFFFF)
