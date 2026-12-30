# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import jtag
from board import Board, Seat
from chip import CLK_PS, fresh
from pulse import start_all

IR, RESET = 0x4000, 0x8000


async def scan(c, n, v=0, ir=0):
    k = (n + 15) // 16
    await c.push(0, [n | ir] + [v >> 16 * i & 0xFFFF for i in range(k)])
    return sum(w << 16 * i for i, w in enumerate(await c.drain(1, k)))


@cocotb.test()
@cocotb.parametrize(half=[60, 8])
async def jtag_host(dut, half):
    c = await fresh(dut)
    b = Board(c)
    # far sits first after tdi, near drives tdo
    far = jtag.Tap(b, 4, 0x4BA00477, tdo=21)
    near = jtag.Tap(b, 5, 0x06433041, tdi=21, id_op=1, data_op=3, data_len=18)
    for t in (b, far, near):
        cocotb.start_soon(t.run())
    lasts = []
    cocotb.start_soon(b.phases(jtag.TCK, lasts))
    await c.run("jtag_host", HALF=half)
    await c.push(0, [RESET])
    assert await scan(c, 64, 0) == 0x4BA00477 << 32 | 0x06433041
    assert far.state == near.state == "idle"
    # instruction capture ends in 01 on every device, all ones is bypass
    assert await scan(c, 9, 0x1FF, IR) == 0b0001_00001
    assert (far.ir, near.ir) == (15, 31)
    assert await scan(c, 18, 0x2BEEF) == 0x2BEEF << 2 & 0x3FFFF
    assert await scan(c, 1, 1) == 0
    # one device alone, other in bypass
    await scan(c, 9, 2 << 5 | 31, IR)
    assert await scan(c, 33, 0) >> 1 == 0x4BA00477
    await scan(c, 9, 15 << 5 | 3, IR)
    await scan(c, 19, 0x15A5A | 1 << 18)
    assert near.data == 0x15A5A
    assert await scan(c, 19, 0) == 0x15A5A
    assert near.data == 0
    await scan(c, 9, 8 << 5 | 31, IR)
    await scan(c, 33, 0xCAFEF00D << 1)
    assert far.data == 0xCAFEF00D
    assert far.state == near.state == "idle" and not b.clashes
    assert min(lasts) >= half * CLK_PS, "tck moves too soon"
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(mhz=[1, 1.75])
async def jtag_target(dut, mhz):
    c = await fresh(dut)
    b = Board(c)
    end = jtag.Tap(b, 5, 0x06433041, tdi=jtag.TDO, tdo=21, id_op=1)
    j = jtag.Controller(b, mhz, tdo=21)
    cocotb.start_soon(b.run())
    await c.run("jtag_tap")
    cocotb.start_soon(end.run())
    await j.reset()
    assert await j.dr(0, 64) == 0x4BA09477 << 32 | 0x06433041
    assert await j.ir(0x1FF, 9) == 0b0001_00001
    assert await j.dr(0x2BEEF, 18) == 0x2BEEF << 2 & 0x3FFFF
    await j.ir(8 << 5 | 31, 9)
    await j.dr(0x89ABCDEF << 1, 33)
    assert await c.read(0, 2) == [0xCDEF, 0x89AB]
    await c.write(0, [0x5678, 0x1234])
    assert await j.dr(0, 33) >> 1 == 0x12345678
    assert not b.clashes


@cocotb.test()
@cocotb.parametrize(mhz=[1, 1.75], moved=[0, 4])
async def jtag_target_walk(dut, mhz, moved):
    """a long random walk beside a model with same registers, compared on every clock, also on four other wires"""
    c = await fresh(dut)
    board = Board(c)
    b = Seat(board, {**{i: i + moved for i in range(4)}, 22: 22})
    twin = jtag.Tap(b, 4, 0x4BA09477, tdo=22)
    j = jtag.Controller(b, mhz)
    cocotb.start_soon(board.run())
    await start_all(c, ("jtag_tap", {f"uio{i}": f"uio{i + moved}" for i in range(4)}))
    cocotb.start_soon(twin.run())
    await j.reset()

    def same():
        on = int(dut.uio_oe.value) >> jtag.TDO + moved & 1
        assert on == (twin.state in ("shdr", "shir")), f"tdo drive in {twin.state}"
        assert b.level[jtag.TDO] == b.level[22], f"tdo in {twin.state}"

    j.watch = same
    rnd = random.Random(1149)
    for _ in range(700):
        # shift states last longer than others
        hold = twin.state in ("shdr", "shir")
        await j.clock(int(rnd.random() < (0.08 if hold else 0.4)), rnd.getrandbits(1))
        if twin.state == "reset":
            await j.clock(0)
    assert len(twin.seen) == 16
    # known instructions with a pause in each scan
    await j.reset()
    for op in (8, 2, 15, 8):
        await j.moves([1, 1, 0, 0])
        await j.shift(op & 3, 2)
        await j.moves([0, 0, 1, 0])
        await j.shift(op >> 2, 2)
        await j.moves([1, 1, 0, 0])
        await j.shift(rnd.getrandbits(13), 13)
        await j.moves([0, 1, 0])
        await j.shift(rnd.getrandbits(40), 40)
        await j.moves([1, 0])
        assert twin.ir == op
    lo, hi = await c.read(0, 2)
    assert hi << 16 | lo == twin.data
