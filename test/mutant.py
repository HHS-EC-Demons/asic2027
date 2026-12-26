# SPDX-License-Identifier: Apache-2.0
"""stops at a first sign that a chip is not right, mutants.py runs this on changed rtl"""

import os
import time

import cocotb

import fuzz
import test_model
from compare import Bench, check


@cocotb.test()
async def questions(dut):
    b = Bench(dut)
    await b.start()
    for name in test_model.ASKS:
        rtl, _, bad, _ = await check(b, test_model.case(name))
        assert not (bad or rtl.off), f"{name}, {(bad or rtl.off)[0]}"


@cocotb.test()
async def programs(dut):
    b = Bench(dut)
    await b.start()
    end, seed = time.time() + float(os.environ.get("SECONDS_EACH", 60)), 0
    while time.time() < end:
        for profile in fuzz.PROFILES:
            if profile == "idle" and seed % 8:      # these take longer
                continue
            case = fuzz.case(seed, profile, 0)
            case.prog.data = {k: 0 for k in range(case.mem[0][1])}
            rtl, _, bad, _ = await check(b, case)
            assert not (bad or rtl.off), f"{profile} {seed}, {(bad or rtl.off)[0]}"
        seed += 1
