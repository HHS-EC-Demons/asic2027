# SPDX-License-Identifier: Apache-2.0
"""counts commands which our guessing flash answers right, and unknown ones which get no answer

bench/rules.py runs this on chips which lack one rule each, so a wrong answer there only counts
"""

import os
import random

import cocotb
from cocotb.triggers import Timer

from test_flash import CASES, ID, around, setup

KNOWN = {0x9F, 0x05, 0x03, 0x0B, 0x06, 0x04, 0x02}
UNKNOWN = [v for v in range(256) if v not in KNOWN]
TURNS = 40


@cocotb.test()
async def commands(dut):
    _, _, f, data = await setup(dut, "flash_guess", 2)
    f.loose = True
    rnd = random.Random(7)
    right = alone = 0
    for _ in range(TURNS):
        for name in CASES:
            await Timer(rnd.randrange(16666) + 1, "ps")
            at = rnd.randrange(256)
            want = {"9f": ID, "05": [0, 0, 0]}.get(name, around(data, at, 3))
            right += await f.frame(CASES[name] + {"03": [at], "0b": [at, 0]}.get(name, []), 3) == want
        alone += await f.frame([rnd.choice(UNKNOWN), *(rnd.randrange(256) for _ in range(4))]) == []
    dut._log.info(f"RULES {right} of {TURNS * len(CASES)} known commands answered right, {alone} of {TURNS} unknown ones left alone")
    assert os.environ.get("RULE", "none") != "none" or (right, alone) == (TURNS * len(CASES), TURNS)
