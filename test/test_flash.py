# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import flash
from board import Board, now
from chip import CLK_PS, fresh

ID = [0x01, 0x02, 0x15]


async def setup(dut, prog, mhz, mode=0, board=Board):
    c = await fresh(dut)
    b = board(c)
    f = flash.Controller(b, mhz, mode)
    cocotb.start_soon(b.run())
    rnd = random.Random(25)
    data = [rnd.getrandbits(8) for _ in range(256)]
    await c.write(256, data)
    await c.run(prog)
    await c.cycles(200)
    return c, b, f, data


def around(data, at, n):
    return [data[(at + i) & 255] for i in range(n)]


@cocotb.test()
@cocotb.parametrize(prog=["flash_plain", "flash_early", "flash_guess"], mode=[0, 3])
async def flash_commands(dut, prog, mode):
    c, b, f, data = await setup(dut, prog, 2, mode)
    assert await f.frame([0x9F], 3) == ID
    assert await f.frame([0x05], 2) == [0, 0]
    assert await f.frame([0x03, 0, 0, 0xFE], 4) == around(data, 0xFE, 4)
    assert await f.frame([0x03, 0x12, 0x34, 0x55], 3) == around(data, 0x55, 3)
    assert await f.frame([0x0B, 0, 0, 0x81, 0xFF], 3) == around(data, 0x81, 3)
    # a program needs write enable first, and enable clears after it
    await f.frame([0x02, 0, 0, 0x10, 0xA1])
    assert (await c.read(256 + 0x10))[0] == data[0x10]
    await f.frame([0x06])
    assert await f.frame([0x05], 2) == [2, 2]
    await f.frame([0x04])
    assert await f.frame([0x05], 1) == [0]
    await f.frame([0x06])
    await f.frame([0x02, 0, 0, 0xFE, 0xA1, 0xB2, 0xC3])
    if prog == "flash_guess":           # stays busy for 10 us
        assert await f.frame([0x05], 1) == [1]
    data[0xFE], data[0xFF], data[0] = 0xA1, 0xB2, 0xC3
    while await f.frame([0x05], 1) != [0]:
        pass
    assert await f.frame([0x03, 0, 0, 0xFD], 5) == around(data, 0xFD, 5)
    await f.frame([0x02, 0, 0, 0x20, 0x00])
    assert await f.frame([0x0B, 0, 0, 0x20, 0], 1) == [data[0x20]]
    # unknown commands and cut frames get no answer and leave no trace
    await f.frame([0xAB, 0, 0, 0, 0])
    for bits in (1, 7, 12, 27, 31):
        await f.frame([], bits=bits)
    await f.frame([0x03, 0, 0], bits=5)
    await f.frame([0x9F])
    assert await f.frame([0x03, 0, 0, 0x33], 2) == around(data, 0x33, 2)
    # clocks for another device while select stays high
    for i in range(21):
        b.drive(flash.SCK, i & 1, "ctrl")
        b.drive(flash.MOSI, i >> 1 & 1, "ctrl")
        await Timer(200, "ns")
        assert not f.driven()
    b.drive(flash.SCK, mode >> 1, "ctrl")
    await Timer(200, "ns")
    assert await f.frame([0x9F], 3) == ID
    assert await f.frame([0x0B, 0, 0, 0x7F, 0], 2) == around(data, 0x7F, 2)
    assert not b.clashes


CASES = {"9f": [0x9F], "05": [0x05], "03": [0x03, 0, 0], "0b": [0x0B, 0, 0]}
# MHz each program has to reach
WANT = {"flash_plain": {"9f": 2.6, "05": 2.3, "03": 4, "0b": 2.6},
        "flash_early": {"9f": 6.8, "05": 6.8, "03": 4, "0b": 6},
        "flash_guess": {"9f": 10.8, "05": 10.8, "03": 5.7, "0b": 17}}


async def good(f, data, name, rnd, tries=5):
    """true if every frame reads back right at this rate, from evenly spread phases of our clock"""
    for i in range(tries):
        await Timer(CLK_PS + i * CLK_PS // tries - now() % CLK_PS, "ps")
        at = rnd.randrange(256)
        send = CASES[name] + {"03": [at], "0b": [at, 0]}.get(name, [])
        want = {"9f": ID, "05": [0, 0, 0]}.get(name, around(data, at, 3))
        got = await f.frame(send, 3)
        if got != want:
            f.b.chip.dut._log.info(f"{name} fails at {500000 / f.half:.2f} MHz, {got}")
            return False
    return True


async def limits(dut, prog, board=Board):
    """raises clock until a command fails, then cuts time between frames"""
    c, b, f, data = await setup(dut, prog, 2, board=board)
    f.loose = True
    f.gap = 2_000_000
    rnd = random.Random(1)
    best = {}

    async def slow():
        f.half = 250000
        await f.frame([0x05], 1)

    for name in CASES:
        mhz = 2.0
        while await good(f, data, name, rnd):
            mhz *= 1.06
            f.half = round(500000 / mhz)
        # more tries confirm a clock, or a lower one
        while True:
            mhz /= 1.06
            assert mhz > 1.9
            await slow()
            f.half = round(500000 / mhz)
            if await good(f, data, name, rnd, 32):
                break
        best[name] = round(mhz, 2)
        # 20 MHz breaks some frames, and one slow frame has to be enough to recover
        f.half = 25000
        for _ in range(4):
            await f.frame(CASES[name] + [0x33] * 5, 2)
        await slow()
        assert await good(f, data, name, rnd)
    for gap in (2000, 1700, 1400, 1200, 1000, 800, 600, 400, 200):
        f.gap = gap * 1000
        if not all([await good(f, data, name, rnd, 32) for name in CASES]):
            break
        best["gap ns"] = gap
    return best


@cocotb.test()
@cocotb.parametrize(prog=["flash_plain", "flash_early", "flash_guess"])
async def flash_limits(dut, prog):
    best = await limits(dut, prog)
    dut._log.info(f"LIMIT {prog} {best}")
    assert all(best[name] >= mhz for name, mhz in WANT[prog].items())
    assert best["gap ns"] <= 1400


@cocotb.test()
@cocotb.parametrize(prog=["flash_plain", "flash_early", "flash_guess"])
async def reply_times(dut, prog):
    """ns from a last command or address bit until miso carries a reply, at 20 clock phases"""
    c, b, f, data = await setup(dut, prog, 2)
    rnd = random.Random(2)
    took = []

    async def watch(clocks):
        await b.fall(flash.CS)
        for _ in range(clocks):
            await b.rise(flash.SCK)
        start = now()
        while not f.driven():
            await dut.uio_oe.value_change
        took.append((now() - start) / 1000)

    for name in ("9f", "05", "03"):
        took.clear()
        for i in range(20):
            send = CASES[name] + ([rnd.randrange(256)] if name == "03" else [])
            await Timer(CLK_PS + i * CLK_PS // 20 - now() % CLK_PS, "ps")
            cocotb.start_soon(watch(8 * len(send)))
            await f.frame(send, 1)
        assert len(took) == 20
        dut._log.info(f"REPLY {prog} {name} {min(took):.0f} to {max(took):.0f} ns")
        if prog == "flash_guess":
            assert max(took) <= 110
