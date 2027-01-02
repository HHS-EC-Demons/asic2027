# SPDX-License-Identifier: Apache-2.0

import cocotb

import spi
from chip import fresh


async def controller(dut, mode, half):
    c = await fresh(dut)
    sent = [0x00, 0xFF, 0xA5, 0x3C, 0x81]
    reply = [0x9F, 0x12, 0x34, 0xE7, 0x01]
    t = spi.Target(lambda: c.uio_level(0), lambda: c.uio_level(3), lambda: c.uio_level(1),
                   lambda v: c.set_uio(2, v), mode, reply)
    await c.run("spi_ctrl", HALF=half, PHASE=mode & 1, INV=mode & 2)
    cocotb.start_soon(t.run())
    await c.push(0, sent[:-1] + [sent[-1] | 0x100])
    assert await c.drain(1, len(sent)) == reply
    assert t.heard == sent and t.frames == 1
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize(mode=[0, 1, 2, 3], half=[30, 6])
async def spi_controller(dut, mode, half):
    await controller(dut, mode, half)


async def cut(c, bits):
    """a frame which ends too soon must not disturb next frame"""
    c.set_uio(0, 0)
    for _ in range(bits):
        await c.cycles(40)
        c.set_uio(3, 1)
        await c.cycles(40)
        c.set_uio(3, 0)
    c.set_uio(0, 1)
    await c.cycles(100)


@cocotb.test()
@cocotb.parametrize(half_ns=[500, 200])
async def spi_target(dut, half_ns):
    c = await fresh(dut)
    c.set_uio(3, 0)
    await c.run("spi_regs")
    await c.write(0, list(range(0x40, 0x50)))
    await spi.transfer(c, [0x05, 0xAA, 0xBB, 0xCC], half_ns)
    assert await c.read(4, 5) == [0x44, 0xAA, 0xBB, 0xCC, 0x48]
    got = await spi.transfer(c, [0x80 | 6, 0, 0, 0, 0], half_ns)
    assert got[1:] == [0xBB, 0xCC, 0x48, 0x49]
    await cut(c, 5)
    got = await spi.transfer(c, [0x80 | 14, 0, 0, 0], half_ns)
    assert got[1:] == [0x4E, 0x4F, 0x40]


@cocotb.test()
@cocotb.parametrize(half_ns=[500, 190])
async def looks_into_memory(dut, half_ns):
    c = await fresh(dut)
    c.set_uio(3, 0)
    await c.run("spi_look", AT=300)
    words = [0x8001, 0xFFFF, 0, 0x5AA5, 0x1234, 0xC33C]
    await c.write(300, words)
    for first, n in (0, 6), (3, 1), (5, 1):
        got = await spi.transfer(c, [first] + [0xFF] * 2 * n, half_ns)
        assert [a << 8 | b for a, b in zip(got[1::2], got[2::2])] == words[first:first + n]
        await cut(c, 11)
        await cut(c, 5)
    await c.write(301, [0xA55A])        # a new word shows in a next frame
    assert (await spi.transfer(c, [1, 0, 0], half_ns))[1:] == [0xA5, 0x5A]
    assert await c.read(300, 6) == [0x8001, 0xA55A, 0, 0x5AA5, 0x1234, 0xC33C]
    s = await c.status()
    assert s["late"] == 0 and s["alive"] == 1


@cocotb.test()
@cocotb.parametrize(mode=[0, 1, 2, 3], half_ns=[1000, 300])
async def answers_from_a_host(dut, mode, half_ns):
    c = await fresh(dut)
    c.set_uio(3, mode >> 1)
    await c.run("spi_device", PHASE=mode & 1, INV=mode & 2)
    for sent, reply in (([0x9F, 0x55, 0xAA], [0x01, 0x80, 0xFE]), ([0x03], [0x7F]), ([0, 1, 2, 3], [0xA5, 0x5A, 0, 0xFF])):
        await c.push(2, reply[:-1] + [reply[-1] | 0x100])
        await c.cycles(40)      # our chip needs a first byte before select falls
        assert await spi.transfer(c, sent, half_ns, mode) == reply
        assert await c.drain(3, len(sent)) == sent
    assert (await c.status())["late"] == 0
