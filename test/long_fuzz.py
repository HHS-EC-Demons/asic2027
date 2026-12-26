# SPDX-License-Identifier: Apache-2.0
"""new random programs for 50 minutes, started by hand with long_fuzz as its set"""

import os

import cocotb

import fuzz
import fuzz_run


@cocotb.test()
async def every_profile(dut):
    first = int(os.environ.get("GITHUB_RUN_NUMBER", 0)) * 10000
    await fuzz_run.run(dut, *fuzz.PROFILES, seconds=3000, first=first)
