# SPDX-License-Identifier: Apache-2.0

import cocotb

import fuzz_run


@cocotb.test()
async def one_thread(dut):
    await fuzz_run.run(dut, "code", "bursts", "coding")
