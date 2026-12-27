# SPDX-License-Identifier: Apache-2.0
"""new random programs for 50 minutes, started by hand with long_fuzz as its set"""

import cocotb

import fuzz
import fuzz_run


@cocotb.test()
async def every_profile(dut):
    await fuzz_run.run(dut, *fuzz.PROFILES, seconds=3000, first=fuzz_run.FRESH)
