# SPDX-License-Identifier: Apache-2.0
"""our chip as a keyboard beside a ps/2 host of opencores.org, whose author tried this host with real keyboards"""

import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from chip import ROOT, asm, fresh

SHIFT, UP = 0x12, 0x75
CODES = dict(zip("abcdefghijklmnopqrstuvwxyz ", bytes.fromhex(          # scan code set 2
    "1c32212324 2b3433433b 424b3a3144 4d152d1b2c 3c2a1d2235 1a29")))


class Host:
    """a driver for their host, keys holds a code, extended, released and a letter for each key it told"""

    def __init__(self, dut):
        self.dut, self.keys = dut, []

    async def start(self):
        d = self.dut
        d.read.value, d.write.value, d.give.value, d.other_rst.value = 0, 0, 0, 1
        cocotb.start_soon(Clock(d.other_clk, 20346, "ps").start())      # 49.152 MHz, for which its timers are set
        for _ in range(4):
            await FallingEdge(d.other_clk)
        d.other_rst.value = 0
        cocotb.start_soon(self.listen())

    async def listen(self):
        d = self.dut
        while True:
            await RisingEdge(d.ready)
            await FallingEdge(d.other_clk)
            self.keys.append((int(d.code.value), int(d.extended.value), int(d.released.value), chr(int(d.ascii.value))))
            d.read.value = 1
            await FallingEdge(d.other_clk)
            d.read.value = 0

    async def told(self, n):
        for _ in range(400):
            if len(self.keys) >= n:
                return self.keys
            await Timer(50, "us")
        raise AssertionError(f"{len(self.keys)} of {n} keys came")

    async def send(self, byte):
        d = self.dut
        await FallingEdge(d.other_clk)
        d.give.value, d.write.value = byte, 1
        await FallingEdge(d.other_clk)
        d.write.value = 0


async def begin(dut, swap=("", "")):
    c, host = await fresh(dut), Host(dut)
    await host.start()
    with open(os.path.join(ROOT, "programs", "ps2_device.s")) as f:
        text = f.read()
    assert swap[0] in text
    await c.load(asm.assemble(text.replace(*swap) if swap[0] else text, "ps2_device"))
    await c.go(0)
    return c, host


def key(code, released=0, extended=0):
    """bytes of a keyboard for one key"""
    return [0xE0] * extended + [0xF0] * released + [code]


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def their_host_reads_our_keys(dut):
    c, host = await begin(dut)
    text, want = "Our Chip", []
    for letter in text:
        code, keys = CODES[letter.lower()], []
        if letter.isupper():
            keys.append((SHIFT, 0, 0))
        keys += [(code, 0, 0), (code, 0, 1)]
        if letter.isupper():
            keys.append((SHIFT, 0, 1))
        want += keys
        await c.push(0, [b for code, ext, rel in keys for b in key(code, rel, ext)])
        await host.told(len(want))
    want += [(UP, 1, 0), (UP, 1, 1)]
    await c.push(0, key(UP, 0, 1) + key(UP, 1, 1))
    keys = await host.told(len(want))
    assert [k[:3] for k in keys] == want
    got = "".join(letter for code, ext, rel, letter in keys if not rel and not ext and code != SHIFT)
    assert got == text, got
    assert not int(dut.clash.value) and (await c.status())["late"] == 0
    dut._log.info(f"PS2 our chip typed {text!r}, their host says {got!r}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def our_keyboard_takes_their_bytes(dut):
    """each byte of theirs gets an answer, as a keyboard gives one"""
    c, host = await begin(dut)
    rnd = random.Random(2)
    given = [0xFF, 0xED, 0x07, 0xF3, 0x00, 0xF4, *(rnd.getrandbits(8) for _ in range(6))]
    for i, byte in enumerate(given):
        await host.send(byte)
        assert await c.drain(1, 1, 3000) == [byte]
        await c.push(0, [0xFA])
        assert (await host.told(i + 1))[-1][:3] == (0xFA, 0, 0)
        await Timer(100, "us")
    assert not int(dut.untaken.value) and not int(dut.clash.value) and (await c.status())["late"] == 0
    dut._log.info(f"PS2 our chip took {len(given)} bytes of their host")


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def at_a_rise_is_too_soon(dut):
    """this host moves data a few us after clock rises, and our first program read each bit right at a rise"""
    c, host = await begin(dut, ("do 9 { p: cz ; p: get c0 }", "do 9 { p: get cz ; p: c0 }"))
    wrong = 0
    for byte in (0xED, 0x02, 0xF4):
        await host.send(byte)
        wrong += await c.drain(1, 1, 3000) != [byte]
        await Timer(300, "us")
    assert wrong == 3
