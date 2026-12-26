# SPDX-License-Identifier: Apache-2.0

import random

import cocotb

import sent
from chip import fresh
from pulse import collect, start_all, trace_uo, us

FRAMES = [(0x0, [0, 0, 0, 0, 0, 0]), (0xF, [15] * 6), (0x3, [5, 3, 14, 1, 10, 8])]


@cocotb.test()
@cocotb.parametrize(tick=[3, 10])
async def sender(dut, tick):
    c = await fresh(dut)
    await c.run("sent_tx", TICK=60 * tick)
    out = trace_uo(c, 0)
    frames = FRAMES if tick == 3 else FRAMES[2:]
    await c.push(0, [w for f in frames for w in sent.words(*f)])
    await us(len(frames) * (56 + 8 * 27 + 40) * tick)
    assert sent.decode(out, tick) == [[s, *d, sent.crc4(d)] for s, d in frames]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize((("tick", "off"), [(3, 0.8), (3, 1.2), (10, 1.0)]))
async def receiver(dut, tick, off):
    rnd = random.Random(tick)
    c = await fresh(dut)
    await c.run("sent_rx", TICK=60 * tick)
    put = lambda v: c.set_ui(0, v)

    async def send(status, data, flip=0, **k):
        await sent.send(put, [status, *data, sent.crc4(data) ^ flip], tick * off, **k)

    # back to back, then with pauses, one of them as long as a sync
    frames = [(rnd.randrange(16), [rnd.randrange(16) for _ in range(6)]) for _ in range(3)]
    if tick == 3:
        frames += FRAMES
    for f, pause in zip(frames, (0, 12, 56, 0, 200, 0)):
        await send(*f, pause=pause)
    want = [w for f in frames for w in sent.words(*f)]
    s, d = FRAMES[2]
    good = sent.words(s, d)
    await send(s, d, flip=4, pause=30)                      # wrong crc
    put(0)
    assert await collect(c, 1, len(want) + 2) == want + [good[0], good[1] | 0x1000]
    await sent.send(put, [s, *d][:4], tick * off)           # cut short
    await send(s, d, low=6)
    await send(s, d, pause=20)
    put(0)
    assert await collect(c, 1, 4) == good * 2
    await us(100)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def chip_to_chip(dut):
    """sender and receiver on one chip, joined outside"""
    c = await fresh(dut)
    await start_all(c, "sent_tx", ("sent_rx", {2: 3}))
    out = trace_uo(c, 0)

    async def wire():
        while True:
            await c.dut.uo_out.value_change
            await us(0.01)
            c.set_ui(0, out.edges[-1][1])

    cocotb.start_soon(wire())
    want = [w for f in FRAMES for w in sent.words(*f)]
    await c.push(0, want)
    await us(3 * 300 * 3)
    assert await collect(c, 1, len(want)) == want
