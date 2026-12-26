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
    # a frame cut short inside a byte must not disturb next frame
    c.set_uio(0, 0)
    for _ in range(5):
        await c.cycles(40)
        c.set_uio(3, 1)
        await c.cycles(40)
        c.set_uio(3, 0)
    c.set_uio(0, 1)
    await c.cycles(100)
    got = await spi.transfer(c, [0x80 | 14, 0, 0, 0], half_ns)
    assert got[1:] == [0x4E, 0x4F, 0x40]
