# SPDX-License-Identifier: Apache-2.0

import cocotb

from test_modbus import be, setup


@cocotb.test()
@cocotb.parametrize(off=[-0.02, 0.02])
async def reads_at_19200(dut, off):
    c, m = await setup(dut, 19200, off)
    await m.ask([17, 3] + be(5, 3), [17, 3, 6] + be(0x1005, 0x1006, 0x1007))
    assert (await c.status())["late"] == 0


@cocotb.test()
async def whole_register_file(dut):
    c, m = await setup(dut, 460800)
    data = [(i * 0x1357) & 0xFFFF for i in range(64)]
    await m.ask([17, 16] + be(0, 64) + [128] + be(*data), [17, 16] + be(0, 64))
    await m.ask([17, 3] + be(0, 64), [17, 3, 128] + be(*data))
    assert (await c.status())["late"] == 0
