# SPDX-License-Identifier: Apache-2.0

import cocotb

import onewire
from chip import fresh
from pulse import Line, collect, trace_uio

RESET, SEARCH, SLOW, FAST = 0x100, 0x2F0, 0x400, 0x401


async def setup(dut, *devices, rise=0.2):
    c = await fresh(dut)
    await c.frame(0xA, addr=2, words=[0x8C, 0])     # dallas crc
    line = Line(c, rise=rise)
    out = trace_uio(c, 0)
    devs = [onewire.Device(line, *a, **k) for a, k in devices]
    for d in devs:
        cocotb.start_soon(d.run())
    await c.run("onewire_ctrl")
    return c, line, out, devs


async def talk(c, words, n=None):
    """send words, keep last n answers"""
    await c.push(0, words)
    got = await collect(c, 1, len(words))
    return got[-n:] if n else got


def dev(*a, **k):
    return a, k


@cocotb.test()
async def model_crc(dut):
    # worked example from maxim application note 27
    assert onewire.crc8([0x02, 0x1C, 0xB8, 0x01, 0, 0, 0]) == 0xA2


@cocotb.test()
async def read_temperature(dut):
    r = onewire.rom(0x28, 0x5A17C3)
    c, _, out, (d,) = await setup(dut, dev(r, thermometer=True), rise=1.0)
    assert await talk(c, [RESET, 0xCC, 0x44]) == [1, 0xCC, 0x44]
    got = await talk(c, [RESET, 0xCC, 0xBE] + [0xFF] * 9, 9)
    assert got[:2] == [0x91, 0x01] and got[8] == onewire.crc8(got[:8])
    assert d.resets == 2 and d.picked == 2
    onewire.check_slots(out.pulses(0), "slow")
    assert (await c.status())["late"] == 0


@cocotb.test()
async def nobody_there(dut):
    c, line, _, _ = await setup(dut)
    assert await talk(c, [RESET]) == [0]
    assert await talk(c, [SEARCH]) == [0]
    line.pull("short")
    assert await talk(c, [RESET]) == [2]
    line.pull("short", False)
    assert await talk(c, [RESET, 0xFF]) == [0, 0xFF]


def words(rom):
    return [rom[i] | rom[i + 1] << 8 for i in range(0, 8, 2)]


async def find(c, n):
    """roms found, as sets of words, with a status for each"""
    await c.push(0, [SEARCH])
    got = await collect(c, 1, 5 * n + 1)
    assert got[-1] == 0
    return {tuple(got[i + 1:i + 5]): got[i] for i in range(0, 5 * n, 5)}


@cocotb.test()
async def search_slow(dut):
    # one device at each end of every timing range
    a, b = onewire.rom(0x28, 0x5A17C3), onewire.rom(0x28, 0x5A17C1)
    c, _, out, devs = await setup(dut, dev(a, onewire.SLOW_EARLY), dev(b, onewire.SLOW_LATE))
    assert await find(c, 2) == {tuple(words(r)): 1 for r in (a, b)}
    assert [d.picked for d in devs] == [1, 1]
    onewire.check_slots(out.pulses(0), "slow")


@cocotb.test()
async def search_overdrive(dut):
    ids = [(1, 0), (0x2D, (1 << 48) - 1), (0x2D, 0x123456789ABC), (0x2D, 0x923456789ABC),
           (1, 1 << 47)]
    roms = [onewire.rom(f, s) for f, s in ids]
    roms[4][7] ^= 0x10                              # this one has a bad crc
    devs = [dev(r, onewire.SLOW_EARLY, [onewire.FAST_EARLY, onewire.FAST_LATE][i % 2])
            for i, r in enumerate(roms)]
    c, _, out, devs = await setup(dut, *devs, rise=0.1)
    assert await talk(c, [RESET, 0x3C]) == [1, 0x3C]
    await c.push(0, [FAST])
    before = len(out.pulses(0))
    assert await find(c, 5) == {tuple(words(r)): 1 + (i == 4) for i, r in enumerate(roms)}
    # pick one device by its rom, then see that only it stays
    assert await talk(c, [RESET, 0x55] + roms[2], 1) == [roms[2][7]]
    await c.cycles(1000)
    assert [d.picked for d in devs] == [2, 2, 3, 2, 2]
    onewire.check_slots(out.pulses(0)[before:], "fast")
    # a long reset brings all of them back to standard speed
    await c.push(0, [SLOW])
    assert await talk(c, [RESET, 0x33], 1) == [0x33]
    assert all(d.t is d.slow for d in devs)
    assert (await c.status())["late"] == 0
