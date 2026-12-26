# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import uart
from chip import fresh
from line import Line

# wire bytes, then messages they carry
SONG = [
    ([0x90, 60, 100], (0x90, 60, 100)),
    ([62, 0], (0x90, 62, 0)),               # running status
    ([0xF8], (0xF8, 0, 0)),                 # clock between messages
    ([0, 101], (0x90, 0, 101)),
    ([0xC5, 7], (0xC5, 7, 0)),
    ([8], (0xC5, 8, 0)),
    ([0xE0, 1, 127], (0xE0, 1, 127)),
    ([0xF2, 3, 4], (0xF2, 3, 4)),
    ([0xF0, 0x7D], (0xF0, 0x7D, 0)),
    ([5], (0xF0, 5, 0)),
    ([0xF7], (0xF7, 0, 0)),
    ([0xF6], (0xF6, 0, 0)),
    ([0xF3, 9], (0xF3, 9, 0)),
    ([0xB3, 7, 127], (0xB3, 7, 127)),
]


def words(messages):
    return [w for s, a, b in messages for w in (s << 8 | a, b)]


@cocotb.test()
@cocotb.parametrize(off=[-0.01, 0.01])
async def hears_song(dut, off):
    c = await fresh(dut)
    await c.run("midi_rx")
    want = words([m for _, m in SONG])
    task = cocotb.start_soon(c.drain(1, len(want), 5000))
    for wire, _ in SONG:
        await uart.send_any(lambda v: c.set_ui(0, v), wire, 31250 * (1 + off))
    assert await task == want
    assert (await c.status())["late"] == 0


@cocotb.test()
async def hears_odd_bytes(dut):
    c = await fresh(dut)
    await c.run("midi_rx")

    async def send(data, flaw=None):
        await uart.send_any(lambda v: c.set_ui(0, v), data, 31250, flaw=flaw)

    await send([1, 2])                      # data before any status
    await send([0x80, 5, 0xFA, 6])          # start message inside a note
    await send([0xF1, 3, 4, 5])             # no running status after a system message
    await send([0x91])
    await send([0x40], "stop")              # broken byte is dropped
    await Timer(320, "us")
    await send([0x41, 0x42])
    want = words([(0xFA, 0, 0), (0x80, 5, 6), (0xF1, 3, 0), (0x91, 0x41, 0x42)])
    assert await c.pull(1, 9) == want + [None]


@cocotb.test()
async def sends_song(dut):
    c = await fresh(dut)
    await c.run("midi_tx")
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    await uart.feed(c, 0, words([m for _, m in SONG]))
    await Timer(8 * 3 * 320, "us")
    got = uart.decode(line, 31250)
    assert [f["data"] for f in got] == [b for wire, _ in SONG for b in wire]
    assert all(f["stop"] for f in got)
    assert max(f["error"] for f in got) < 0.01
    assert (await c.status())["late"] == 0
