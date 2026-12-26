# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import hdlc
from chip import fresh, program

GOOD, BAD, ABORT = 0x100, 0x200, 0x300
FRAMES = [[0xFF, 0x03, 0x7E, 0x7D, 0xFF, 0xFF, 0xFF], [0x01, 0x3F], [0xFC, 0xF8, 0x1F] * 5, [0] * 9]


async def begin(dut, entry, rate, nrzi):
    c = await fresh(dut)
    await c.frame(10, addr=2, words=[0x8408, 0])
    prog = program("hdlc", HALF=round(30e6 / rate), NRZI=16 * nrzi)
    await c.load(prog)
    await c.go(prog.labels[entry])
    return c


async def collect(c, frames, tries=700):
    for f in frames:
        f = [f] if isinstance(f, int) else f
        assert await c.drain(1, len(f), tries) == f


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(kind=["clocked", "clocked nrzi", "locked nrzi"], rate=[1e6, 256e3])
async def hears(dut, kind, rate):
    entry = kind.split()[0]
    nrzi = "nrzi" in kind
    c = await begin(dut, entry, rate, nrzi)
    frames = FRAMES if rate == 1e6 else FRAMES[:2]
    clock = (lambda v: c.set_ui(1, v)) if entry == "clocked" else None
    for error in (0, 0.01, -0.01) if rate == 1e6 else (0.01, -0.01):
        line = hdlc.Line(lambda v: c.set_ui(0, v), clock, rate * (1 + error), nrzi)
        bits = [1] * 20 + hdlc.FLAG
        # one flag between frames, then flags that share a zero, then a pause of ones
        bits += hdlc.frame(frames[0]) + hdlc.FLAG + hdlc.frame(frames[1]) + hdlc.FLAG + hdlc.FLAG[1:] * 2
        # cut off, wrong crc, too short
        bits += hdlc.frame(frames[0])[:29] + [1] * 9 + hdlc.FLAG
        bits += hdlc.frame(frames[1], spoil=True) + hdlc.FLAG + [0, 1] * 6 + hdlc.FLAG
        for f in frames:
            bits += hdlc.frame(f) + hdlc.FLAG
        sender = cocotb.start_soon(line.send(bits + [1] * 20))
        await collect(c, [frames[0], GOOD, frames[1], GOOD, frames[0][:1], ABORT,
                          frames[1], BAD, BAD])
        for f in frames:
            await collect(c, [f, GOOD])
        await sender
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(nrzi=[0, 1], rate=[1e6, 64e3])
async def sends(dut, nrzi, rate):
    c = await begin(dut, "send", rate, nrzi)
    frames = FRAMES if rate == 1e6 else FRAMES[:2]
    bit = 2 * round(30e6 / rate) * 16666
    sent = frames + [[0x7E, 0xFF, 0xFF]]
    # a stuffed bit per five, a crc, and flags while a next frame loads
    span = bit * sum(len(f) * 10 + 70 for f in sent) + 200_000_000
    data = cocotb.start_soon(hdlc.record(dut.uo_out, 0, span))
    clock = cocotb.start_soon(hdlc.record(dut.uo_out, 1, span))
    for f in sent:
        while (await c.status())["queues"] & 1:
            await c.cycles(20)
        await c.push(0, f[:-1] + [f[-1] | (0x100 if f in frames else 0x200)])
    await data
    await clock
    bits = hdlc.with_clock(data.result(), clock.result(), bit // 2 - 1, bit // 2 - 1)
    assert hdlc.parse(hdlc.unwrap(bits, nrzi)) == frames + ["abort"]
    if nrzi:
        alone = hdlc.without_clock(data.result(), bit, 1)
        assert hdlc.parse(hdlc.unwrap(alone, 1)) == frames + ["abort"]
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def talks_to_itself(dut):
    """sender and receiver at once, joined by outside wires"""
    c = await fresh(dut)
    await c.frame(10, addr=2, words=[0x8408, 0])
    prog = program("hdlc", HALF=20, NRZI=16)
    await c.load(prog)
    await c.go(prog.labels["locked"])
    await c.go(prog.labels["send"])

    async def wire():
        while True:
            await dut.uo_out.value_change
            await Timer(5, "ns")
            c.set_ui(0, c.uo(0))

    cocotb.start_soon(wire())
    for f in FRAMES:
        await c.push(0, f[:-1] + [f[-1] | 0x100])
        await collect(c, [f, GOOD])
    await Timer(1, "us")
    assert (await c.status())["late"] == 0
