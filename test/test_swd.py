# SPDX-License-Identifier: Apache-2.0

import cocotb

import swd
from board import Board
from chip import fresh

AP, READ, RESET, SWITCH = 1, 2, 0x100, 0x200


def words(v):
    return [v & 0xFFFF, v >> 16]


class Host:
    def __init__(self, chip):
        self.c = chip

    async def get(self, ap, addr):
        await self.c.push(0, [ap | READ | addr])
        ack = (await self.c.drain(1, 1))[0]
        if ack & 7 != swd.OK:
            return ack, None
        lo, hi = await self.c.drain(1, 2)
        return ack, hi << 16 | lo

    async def put(self, ap, addr, v):
        await self.c.push(0, [ap | addr] + words(v))
        return (await self.c.drain(1, 1))[0]


@cocotb.test()
@cocotb.parametrize(clocks=[(30, 30), (3, 14)])
async def swd_host(dut, clocks):
    c = await fresh(dut)
    b = Board(c)
    t = swd.Target(b)
    cocotb.start_soon(b.run())
    cocotb.start_soon(t.run())
    h = Host(c)
    await c.run("swd_host", LOW=clocks[0], HIGH=clocks[1], TRIES=20)
    # a port still in jtag mode hears no line reset
    await c.push(0, [RESET])
    assert await c.drain(1, 1) == [0]
    assert await h.get(0, 0) == (7, None)
    await c.push(0, [SWITCH])
    assert await c.drain(1, 1) == [0]
    assert await h.get(0, 0) == (1, 0x0BC11477)
    # debug port, then posted reads from an access port
    assert await h.put(0, 4, 0x50000000) == 1
    assert await h.get(0, 4) == (1, 0xF0000000)
    assert await h.put(1, 4, 0x20000001) == 1
    assert await h.put(1, 12, 0xFFFFFFFF) == 1
    assert await h.get(1, 4) == (1, 0)
    assert await h.get(1, 12) == (1, 0x20000001)
    assert await h.get(0, 12) == (1, 0xFFFFFFFF)
    # a busy port, first for a while and then for good
    t.busy, n = 3, len(t.log)
    assert await h.put(1, 0, 0x12345678) == 1
    assert [r[3] for r in t.log[n:]] == [2, 2, 2, 1] and t.ap[0] == 0x12345678
    t.busy = 1000
    assert await h.get(1, 0) == (2, None)
    t.busy = 0
    # a fault lasts until an abort
    t.sticky = True
    assert await h.get(1, 0) == (4, None)
    assert await h.put(1, 0, 5) == 4
    assert await h.put(0, 0, 0x1E) == 1
    assert (await h.get(1, 0))[0] == 1
    assert await h.get(0, 12) == (1, 0x12345678)
    t.flip = 1
    assert await h.get(0, 0) == (9, 0x0BC11477)
    # a line reset brings back a port which lost its place
    t.awake = False
    assert await h.get(0, 0) == (7, None)
    await c.push(0, [RESET])
    assert await c.drain(1, 1) == [0]
    assert await h.get(0, 0) == (1, 0x0BC11477)
    assert "bad request" not in t.log and not b.clashes
    want = sum(clocks) * 16666
    assert want - 10 <= t.shortest <= want + 10
    assert (await c.status())["late"] == 0
