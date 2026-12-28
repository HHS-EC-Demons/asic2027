# SPDX-License-Identifier: Apache-2.0
"""wires a device leaves over hold any level or change at random"""

import cocotb

from test_nine import TALKS, meet


@cocotb.test()
@cocotb.parametrize(kind=list(TALKS), late=[False, True])
async def beside_noise(dut, kind, late):
    await meet(dut, kind, 3 + late, late, busy=True)
