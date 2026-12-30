# SPDX-License-Identifier: Apache-2.0

import random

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


@cocotb.test()
@cocotb.parametrize(mhz=[1, 4])
async def swd_target(dut, mhz):
    c = await fresh(dut)
    b = Board(c)
    p = swd.Probe(b, mhz)
    cocotb.start_soon(b.run())
    await c.run("swd_target")
    assert await p.request(0, 1, 0) == 7
    await p.switch()
    assert await p.get(0, 0) == (1, 0x2BA01477)
    # back to back, no idle clocks
    assert await p.put(0, 4, 0x50000000) == 1
    assert await p.get(0, 4) == (1, 0x50000000)
    vals = [0x11223344, 0x55667788, 0x99AABBCC, 0xDDEEFF01]
    for i, v in enumerate(vals):
        assert await p.put(1, i * 4, v) == 1
    # each ap read gives value of a read before it
    got = [await p.get(1, i * 4) for i in (0, 3, 1, 2)] + [await p.get(0, 12)]
    assert got[1:] == [(1, vals[i]) for i in (0, 3, 1, 2)]
    await p.send(0, 40)
    assert await p.get(0, 12) == (1, vals[2])
    # bad parity on data makes a fault, abort clears it
    assert await p.put(1, 0, 0xDEADBEEF, spoil=1) == 1
    await p.send(0, 8)
    assert (await p.get(1, 0))[0] == 4
    assert await p.put(1, 0, 1) == 4
    assert await p.get(0, 0) == (1, 0x2BA01477)
    assert await p.put(0, 0, 0x1E) == 1
    assert (await p.get(1, 0))[0] == 1
    assert await p.get(0, 12) == (1, vals[0])
    # a busy access port answers wait
    await c.write(33, [2])
    assert await p.get(1, 0) == (2, None)
    assert await p.get(0, 0) == (1, 0x2BA01477)
    await c.write(33, [1])
    assert (await p.get(1, 0))[0] == 1
    # bad parity in a request gets no answer until a line reset
    assert await p.request(0, 1, 0, spoil=16) == 7
    assert await p.request(0, 1, 0) == 7
    await p.reset()
    assert await p.get(0, 0) == (1, 0x2BA01477)
    # a line reset in place of write data
    assert await p.request(1, 0, 0) == 1
    await p.clock()
    await p.reset()
    assert await p.get(0, 0) == (1, 0x2BA01477)
    assert not b.clashes


@cocotb.test()
@cocotb.parametrize(mhz=[0.2, 1, 4])
async def swd_mem(dut, mhz):
    """a debugger switches power on and fills memory, in same steps as openocd"""
    rnd = random.Random(round(10 * mhz))
    c = await fresh(dut)
    b = Board(c)
    p = swd.Probe(b, mhz)
    cocotb.start_soon(b.run())
    await c.run("swd_mem")
    assert await p.request(0, 1, 0) == 7
    await p.switch()
    assert await p.get(0, 0) == (1, 0x2BA01477)
    assert await p.put(0, 0, 0x1E) == 1
    assert await p.put(0, 8, 0) == 1
    assert await p.put(0, 4, 0x50000020) == 1
    assert await p.put(0, 4, 0x50000000) == 1
    assert await p.get(0, 4) == (1, 0xF0000000)         # both powers are on
    assert await p.put(0, 4, 0x50000001) == 1           # overrun detection
    # last bank of its memory port
    assert await p.put(0, 8, 0xF0) == 1
    got = [await p.get(1, a) for a in (4, 8, 12)] + [await p.get(0, 12)]
    assert got[1:] == [(1, 0), (1, 0xFFFFFFFF), (1, 0x24770011)]
    # words go in and come back out, with no idle clock between two requests
    assert await p.put(0, 8, 0) == 1
    words = [rnd.getrandbits(32) for _ in range(100 if mhz > 1 else 12)]
    assert await p.put(1, 0, 0x23000052) == 1
    assert await p.put(1, 4, 0x20000200) == 1
    for v in words:
        assert await p.put(1, 12, v) == 1
    assert await p.put(1, 4, 0x20000200) == 1
    got = [await p.get(1, 12) for _ in words] + [await p.get(0, 12)]
    assert got[1:] == [(1, v) for v in words]
    assert (await p.get(1, 4))[0] == 1
    assert await p.get(0, 12) == (1, 0x20000200 + 4 * len(words))
    assert (await p.get(1, 0))[0] == 1
    assert await p.get(0, 12) == (1, 0x03000052)
    halves = await c.read(256, 2 * len(words))
    assert halves == [h for v in words for h in (v & 0xFFFF, v >> 16)]
    # a damaged word changes nothing and makes a fault, which goes once a host clears it
    assert await p.put(1, 4, 0x20000200) == 1
    assert await p.put(1, 12, ~words[0] & 0xFFFFFFFF, spoil=1) == 1
    ack = await p.request(1, 0, 12)
    await p.send(0xFFFFFFFF, 33)
    assert ack == 4
    ack = await p.request(1, 1, 12)
    await p.read(33)
    assert ack == 4
    assert await p.get(0, 4) == (1, 0xF0000081)
    assert await p.put(0, 0, 0x1E) == 1
    assert await p.get(0, 4) == (1, 0xF0000001)
    assert (await p.get(1, 12))[0] == 1
    assert await p.get(0, 12) == (1, words[0])
    # a line reset in place of data
    assert await p.request(1, 0, 12) == 1
    await p.clock()
    await p.reset()
    assert await p.get(0, 0) == (1, 0x2BA01477)
    assert await c.read(258, 2) == [words[1] & 0xFFFF, words[1] >> 16]
    s = await c.status()
    assert s["late"] == 0 and s["alive"] == 3 and not b.clashes
