# SPDX-License-Identifier: Apache-2.0
"""our chip plays a controller and a part of sigrok's catalogue at once, joined by wires outside"""

import os

import cocotb
from cocotb.triggers import First, Timer

import catalogue
from chip import ROOT, asm, fresh

ROOM = 8            # words in a queue before we read answers


async def wires(c, *pairs):
    """each pad hears its own wire, and a pair is one wire which either pad pulls low"""
    d = c.dut
    while True:
        out, oe = int(d.uio_out.value), int(d.uio_oe.value)
        c.uio = (out | ~oe) & 0xFF
        for a, b in pairs:
            if not c.uio >> a & c.uio >> b & 1:
                c.uio &= ~(1 << a | 1 << b)
        d.uio_in.value = c.uio
        await First(d.uio_out.value_change, d.uio_oe.value_change)
        await Timer(1, "ps")


def text(name, turned=False):
    with open(os.path.join(ROOT, "programs", name + ".s")) as f:
        s = f.read()
    if turned:      # some parts want select high in a frame
        for a, b in ("uio0, high", "uio0, low"), ("uio0 high", "uio0 low"), ("fall: }\n", "rise: }\n"):
            s = s.replace(a, "?").replace(b, a).replace("?", b)
    return s


async def pair(c, ctrl, part, turned=False, **defs):
    """a controller at 0 and a part behind it"""
    ctrl = asm.assemble(text(ctrl, turned), ctrl, {k: v for k, v in defs.items() if k not in ("ADDR", "TURN")})
    at = len(ctrl.code)
    part = asm.assemble("halt\n" * at + text(part, turned), part, defs)
    part.code = part.code[at:]
    await c.load(ctrl)
    await c.load(part, at)
    await c.go(at)
    await c.go(0)


@cocotb.test()
@cocotb.parametrize(part=list(catalogue.SPI))
async def spi(dut, part):
    p = catalogue.SPI[part]
    c = await fresh(dut)
    cocotb.start_soon(wires(c))
    await pair(c, "spi_ctrl", "spi_device", p.turned, PHASE=p.mode & 1, INV=p.mode & 2)
    for line in p.lines:
        sent, answer = catalogue.frame(line[0])
        heard, got = [], []
        last = [0] * (len(sent) - 1) + [0x100]
        for i in range(0, len(sent), ROOM):
            cut = slice(i, i + ROOM)
            await c.push(2, [a | b for a, b in zip(answer[cut], last[cut])])
            await c.push(0, [a | b for a, b in zip(sent[cut], last[cut])])
            got += await c.drain(1, len(sent[cut]))
            heard += await c.drain(3, len(sent[cut]))
        assert (heard, got) == (sent, answer), line[0]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(part=list(catalogue.I2C))
async def i2c(dut, part):
    p = catalogue.I2C[part]
    c = await fresh(dut)
    cocotb.start_soon(wires(c, (2, 4), (3, 5)))
    slow = {} if p.khz == 400 else dict(LOW=300, STEP=290)
    messages = [catalogue.message(line[0]) for line in p.lines]
    turn = any(way == "t" for parts in messages for way, _, _ in parts)
    await pair(c, "i2c_ctrl", "i2c_device", ADDR=messages[0][0][1], TURN=int(turn), **slow)
    for line, parts in zip(p.lines, messages):
        steps = []          # word for a controller and what it gives back, word for a part and what that one tells
        for way, addr, data in parts:
            word = 0x100 | addr << 1 | (way == "r")
            steps.append((word, 0, None, word))
            if way == "w":
                steps += [(v, 0, None, v) for v in data]
            else:
                steps += [(0x400, v, v, None) for v in data[:-1]] + [(0xC00, data[-1], data[-1], None)]
        steps[-1] = (steps[-1][0] | 0x200, *steps[-1][1:])
        for i in range(0, len(steps), ROOM):
            words, back, answers, heard = ([v for v in x if v is not None] for x in zip(*steps[i:i + ROOM]))
            await c.push(2, answers)
            await c.push(0, words)
            assert await c.drain(1, len(back)) == back, line[0]
            assert await c.drain(3, len(heard)) == heard, line[0]
    await c.cycles(400)
    assert (await c.status())["late"] == 0
