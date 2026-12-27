# SPDX-License-Identifier: Apache-2.0
"""any instructions in any order for 50 minutes, started by hand with long_loose as its set"""

import os

import cocotb

import loose


@cocotb.test()
async def any_order(dut):
    await loose.run(dut, seconds=3000, first=int(os.environ.get("GITHUB_RUN_NUMBER", 0)) * 100000)
