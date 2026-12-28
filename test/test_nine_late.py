# SPDX-License-Identifier: Apache-2.0
"""a device already talks when our chip begins to listen"""

import cocotb

from test_nine import TALKS, meet


@cocotb.test()
@cocotb.parametrize(kind=list(TALKS), seed=[1, 2])
async def in_mid_traffic(dut, kind, seed):
    await meet(dut, kind, seed, late=True)
