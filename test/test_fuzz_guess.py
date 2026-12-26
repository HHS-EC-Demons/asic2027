# SPDX-License-Identifier: Apache-2.0

import cocotb

import fuzz_run


@cocotb.test()
async def copies_and_tape(dut):
    await fuzz_run.run(dut, "guesses", "tape")
