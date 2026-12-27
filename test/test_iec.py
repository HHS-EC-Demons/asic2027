# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import fresh
from iec import FAST, SLOW, Drive
from pulse import collect, us


@cocotb.test()
@cocotb.parametrize(n=[3, 1])
async def controller(dut, n):
    """our chip saves to a drive, loads its file, then calls a device which is not there"""
    c = await fresh(dut)
    await c.run("iec")
    drive = Drive(c, FAST if n == 3 else SLOW, 8, [0x00, 0xFF, 0xA6][-n:])
    save = [0x48, 0x00][:n - 1] + [0x249]
    await c.push(0, [0x128, 0x1F2] + save + [0x13F, 0x148, 0x162, 0x400, 0x15F])
    assert await collect(c, 2, 1) == [0]
    assert drive.heard == [0x128, 0x1F2] + save + [0x13F]
    drive.heard.clear()
    assert await collect(c, 1, n) == drive.file[:-1] + [0x2A6]
    assert await collect(c, 2, 1) == [0]
    assert drive.heard == [0x148, 0x162, 0x15F]
    if n == 3:
        await c.push(0, [0x129, 0x1F0, 0x48, 0x13F])
        assert await collect(c, 2, 1) == [1]
        await us(100)
        assert drive.atn.level and drive.clk.level and drive.data.level
    assert (await c.status())["late"] == 0
