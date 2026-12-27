# SPDX-License-Identifier: Apache-2.0
"""any instructions in any order for 50 minutes, started by hand with long_loose as its set"""

import cocotb

import fuzz_run
import loose


@cocotb.test()
async def any_order(dut):
    await loose.run(dut, seconds=3000, first=fuzz_run.FRESH)
