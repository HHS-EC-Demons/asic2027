# SPDX-License-Identifier: Apache-2.0
"""lin responder at 10417 baud and at 2400, slowest common rate"""

import cocotb

import lin
from test_lin_resp import fetch, setup


@cocotb.test()
@cocotb.parametrize(baud=[2400, 10417])
async def answers_slowly(dut, baud):
    c, bus = await setup(dut)
    node = lin.Node(bus, baud)
    assert await fetch(bus, node, 0x3D, 1) == [0xFF, lin.checksum([0xFF])]
    assert (await c.status())["late"] == 0
