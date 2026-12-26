# SPDX-License-Identifier: Apache-2.0

import cocotb

from test_can_rate import RATES, find


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=RATES)
async def finds_rate_after_noise(dut, kbit):
    await find(dut, kbit, 1)
