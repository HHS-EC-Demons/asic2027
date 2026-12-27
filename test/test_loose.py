# SPDX-License-Identifier: Apache-2.0

import cocotb

import loose


@cocotb.test()
async def any_order(dut):
    await loose.run(dut)
