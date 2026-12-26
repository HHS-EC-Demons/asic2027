# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import jtag
from board import Board
from chip import fresh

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
    assert (await c.status())["late"] == 0
