# SPDX-License-Identifier: Apache-2.0
"""limits of three flash programs once real pads add time to each level, out of our chip and into it"""

import os
import sys

import cocotb

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bench"))
from slow_pads import Pads  # noqa: E402
from test_flash import CASES, limits  # noqa: E402


@cocotb.test()
@cocotb.parametrize(prog=["flash_plain", "flash_early", "flash_guess"], ns=[5, 10])
async def slower_pads(dut, prog, ns):
    best = await limits(dut, prog, lambda chip: Pads(chip, ns * 1000))
    dut._log.info(f"PADS {ns} ns {prog} {best}")
    if prog == "flash_guess":
        assert min(best["9f"], best["05"]) >= 10 and best["03"] >= 5 and best["0b"] >= 13
    assert all(best[name] >= 2.2 for name in CASES) and best["gap ns"] <= 1400
