# SPDX-License-Identifier: Apache-2.0

import cocotb

import onewire
from pulse import us
from test_ds18b20 import ROM, setup


@cocotb.test()
async def found_by_search(dut):
    c, line, m = await setup(dut, slot=65)
    other = onewire.rom(0x28, 0x0000B4C5D6E5)
    cocotb.start_soon(onewire.Device(line, other).run())
    assert sorted(await m.search()) == sorted([ROM, other])
    await us(100)
    assert (await c.status())["late"] == 0
