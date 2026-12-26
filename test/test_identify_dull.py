# SPDX-License-Identifier: Apache-2.0
"""repeated letters on a wire that idles high"""

import cocotb

from test_identify import DULL, dull


@cocotb.test()
@cocotb.parametrize(text=DULL, baud=[460800, 115200, 57600])
async def finds_rate(dut, text, baud):
    await dull(dut, text, baud, 0)
