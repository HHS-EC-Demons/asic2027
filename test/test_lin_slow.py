# SPDX-License-Identifier: Apache-2.0
"""lin responder at 2400 baud, slowest common rate"""

import cocotb

import lin
from test_lin_resp import fetch, setup


@cocotb.test()
async def answers_at_2400(dut):
    c, bus = await setup(dut)
    node = lin.Node(bus, 2400)
    assert await fetch(bus, node, 0x3D, 1) == [0xFF, lin.checksum([0xFF])]
    assert (await c.status())["late"] == 0
