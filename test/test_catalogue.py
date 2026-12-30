# SPDX-License-Identifier: Apache-2.0
"""our chip plays a controller and a part of sigrok's catalogue at once, joined by wires outside"""

import os

import cocotb
from cocotb.triggers import First, Timer

import catalogue
from chip import ROOT, asm, fresh

CLK = 60e6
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


async def together(c, *programs):
    """starts several programs behind each other"""
    at, starts = 0, []
    for name, s, defs in programs:
        prog = asm.assemble("halt\n" * at + s, name, defs)
        starts.append(at)
        prog.code, at = prog.code[at:], len(prog.code)
        await c.load(prog, starts[-1])
    for pc in starts:
        await c.go(pc)


@cocotb.test()
@cocotb.parametrize(part=[cocotb.Param(k, k) for k in catalogue.SPI])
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
@cocotb.parametrize(part=[cocotb.Param(k, k) for k in catalogue.I2C])
async def i2c(dut, part):
    p = catalogue.I2C[part]
    c = await fresh(dut)
    cocotb.start_soon(wires(c, (2, 4), (3, 5)))
    slow = {} if p.khz == 400 else dict(HIGH=290, DELAY=110)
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


async def crossed(c):
    """two serial lines, and each side hears what its other side sends"""
    while True:
        c.set_ui(1, c.uo(0))
        c.set_ui(0, c.uo(1))
        await c.dut.uo_out.value_change
        await Timer(1, "ps")


@cocotb.test()
@cocotb.parametrize(part=[cocotb.Param(k, k) for k in catalogue.UART])
async def uart(dut, part):
    p = catalogue.UART[part]
    c = await fresh(dut)
    cocotb.start_soon(crossed(c))
    bit = dict(BIT=round(CLK / p.baud))
    send, hear = text("uart_tx"), text("uart_rx")
    await together(c, ("host_tx", send, bit), ("host_rx", hear, bit),
                   ("part_tx", send.replace("uo0", "uo1").replace("pull x, 0", "pull x, 2"), bit),
                   ("part_rx", hear.replace("ui0", "ui1").replace("push 1", "push 3"), bit))
    for line in p.lines:
        who, data = catalogue.serial(line[0])
        for i in range(0, len(data), 16):
            await c.push(0 if who == ">" else 2, data[i:i + 16])
            assert await c.drain(3 if who == ">" else 1, len(data[i:i + 16])) == data[i:i + 16], line[0]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(part=[cocotb.Param(k, k) for k in catalogue.ONEWIRE])
async def onewire(dut, part):
    c = await fresh(dut)
    cocotb.start_soon(wires(c, (0, 1)))
    await together(c, ("part", text("onewire_device"), {}), ("ctrl", text("onewire_ctrl"), {}))
    for line in catalogue.ONEWIRE[part].lines:
        slots = catalogue.slots(line[0])
        await c.push(0, [0x100])
        for i in range(0, len(slots), ROOM):
            cut = slots[i:i + ROOM]
            script = [v if mine else 0x100 for v, mine in cut]
            script[-1] |= 0x200 * (i + ROOM >= len(slots))
            await c.push(2, script)
            await c.push(0, [0xFF if mine else v for v, mine in cut])
            if i == 0:
                assert await c.drain(1, 1, 4000) == [1], "no part answers a reset"
            assert await c.drain(1, len(cut), 4000) == [v for v, _ in cut], line[0]
            heard = [v for v, mine in cut if not mine]
            assert await c.drain(3, len(heard)) == heard, line[0]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(part=[cocotb.Param(k, k) for k in catalogue.JTAG])
async def jtag(dut, part):
    c = await fresh(dut)
    cocotb.start_soon(wires(c))
    await together(c, ("part", text("jtag_device"), {}), ("host", text("jtag_host"), dict(HALF=60)))
    await c.push(0, [0x8000])
    for line in catalogue.JTAG[part].lines:
        ir, n, out, back = catalogue.scan(line[0])
        await c.push(2, back + [0] * (n % 16 == 0))
        await c.push(0, [n | 0x4000 * ir, *out])
        assert await c.drain(1, len(back)) == back, line[0]
        assert await c.drain(3, len(out)) == out, line[0]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def mouse(dut):
    """one data wire, on which a part answers"""
    c = await fresh(dut)
    cocotb.start_soon(wires(c))
    await together(c, ("part", text("spi3_device"), {}), ("ctrl", text("spi3_ctrl"), dict(HALF=60)))
    for line in catalogue.MOUSE:
        slots = catalogue.slots(line[0])
        await c.push(2, [v if part else 0x100 for v, part in slots])
        await c.push(0, [(0x200 if part else v) | 0x100 * (i == len(slots) - 1) for i, (v, part) in enumerate(slots)])
        heard, got = ([v for v, part in slots if part == want] for want in (False, True))
        assert await c.drain(3, len(heard)) == heard, line[0]
        assert await c.drain(1, len(got)) == got, line[0]
    await c.cycles(600)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def screen(dut):
    """a fourth wire tells commands from data"""
    c = await fresh(dut)
    cocotb.start_soon(wires(c))
    await together(c, ("part", text("display").replace("push 1", "push 3"), {}), ("ctrl", text("spi_dc"), dict(HALF=8)))
    for line in catalogue.SCREEN:
        words = [v | 0x100 * (i > 0) for i, v in enumerate(bytes.fromhex(line[0]))]
        sent = words[:-1] + [words[-1] | 0x200]
        for i in range(0, len(words), ROOM):
            await c.push(0, sent[i:i + ROOM])
            assert await c.drain(3, len(words[i:i + ROOM])) == words[i:i + ROOM], line[0]
        assert await c.drain(1, 1) == [0]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def fibre(dut):
    """registers of clause 45, an address and then a read"""
    c = await fresh(dut)
    cocotb.start_soon(wires(c, (2, 4), (3, 5)))
    part = text("mdio_phy").replace("uio3", "uio5").replace("uio2", "uio4")
    await together(c, ("part", part, dict(PHY=4, DEV=1)), ("ctrl", text("mdio_ctrl"), {}))
    for addr, value, *_ in catalogue.FIBRE:
        await c.write(32 + addr % 64, [value])
    for addr, value, *_ in catalogue.FIBRE:
        await c.push(0, [4 << 7 | 1 << 2 | 2, addr, 3 << 12 | 4 << 7 | 1 << 2 | 2])
        assert await c.drain(1, 3) == [0, 0, value], hex(addr)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def knob(dut):
    """a knob turns and a counter follows"""
    c = await fresh(dut)

    async def crossed():
        while True:
            c.set_ui(0, c.uo(0))
            c.set_ui(1, c.uo(1))
            await c.dut.uo_out.value_change
            await Timer(1, "ps")
    cocotb.start_soon(crossed())
    await c.write(0, [0, 0])
    await together(c, ("knob", text("encoder"), dict(EDGE=600)))
    await c.cycles(50)
    prog = asm.assemble("halt\n" * 64 + text("quadrature"), "quadrature")
    prog.code = prog.code[64:]
    await c.load(prog, 64)
    await c.go(64)
    at = 0
    for n in catalogue.KNOB:
        at += n
        await c.push(0, [n & 0xFFFF])
        assert await c.drain(1, 1) == [0]
        await c.cycles(100)
        assert await c.read(0, 2) == [at & 0xFFFF, 0]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def digits(dut):
    """one digit after another lights up, and no segment moves while one is lit"""
    c = await fresh(dut)
    shown, _ = catalogue.DIGITS
    await c.write(0, shown)
    await together(c, ("digits", text("led_digits"), {}))
    seen, lit = [], None
    for _ in range(14):
        while lit is None or lit == [i for i in range(4) if not c.uo(i)]:
            await c.dut.uo_out.value_change
            await Timer(1, "ns")
            now = [i for i in range(4) if not c.uo(i)]
            assert len(now) < 2, "two digits are lit at once"
            if now:
                break
        lit = [i for i in range(4) if not c.uo(i)]
        levels = [c.uio_level(i) for i in range(8)]
        seen.append((lit[0], levels))
        await c.dut.uo_out.value_change
        await Timer(1, "ns")
        assert levels == [c.uio_level(i) for i in range(8)], "a segment moved while its digit was lit"
        lit = None
    font = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0x77, 0x7C, 0x39, 0x5E, 0x79, 0x71]
    for i, (n, levels) in enumerate(seen):
        assert n == i % 4
        v = font[shown[n] & 15] | (shown[n] & 16) << 3
        assert levels == [v >> k & 1 for k in range(8)], f"digit {n}"
    assert (await c.status())["late"] == 0


@cocotb.test()
async def servo(dut):
    """one width in each frame"""
    c = await fresh(dut)
    await c.write(0, catalogue.SERVO[:1] * 8)
    await together(c, ("servo", text("servo"), dict(FRAME=3000)))
    for width in catalogue.SERVO[1:] + catalogue.SERVO[-1:]:
        await Timer(1500, "us")
        await c.write(0, [width] * 8)       # counts from next frame on
        await Timer(1500, "us")
    await Timer(700, "us")
    assert (await c.status())["late"] == 0
