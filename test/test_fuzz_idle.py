# SPDX-License-Identifier: Apache-2.0

import cocotb

import fuzz_run


@cocotb.test()
async def long_waits(dut):
    await fuzz_run.run(dut, "idle")
