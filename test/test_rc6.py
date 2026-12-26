# SPDX-License-Identifier: Apache-2.0

import cocotb

import ir
from test_rc5 import both_ways


@cocotb.test()
async def rc6(dut):
    words = [[0x0, 0x04A5], [0x1, 0xFF00]]  # mode 0, with toggle in second one
    apart = await both_ways(dut, "rc6", words[0] + words[1], [ir.rc6(*w) for w in words], words, REST=24)
    assert abs(apart - (52 + 24) * 444.4) < 60
