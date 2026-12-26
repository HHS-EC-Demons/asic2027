# SPDX-License-Identifier: Apache-2.0
"""300 baud, where one bit takes 200000 clocks"""

import cocotb

import uart
from test_uart import listener, talker
from cocotb.triggers import Timer


@cocotb.test()
async def tx_300(dut):
    c, line = await talker(dut, 300, 5, "even", 1, [0x13])
    await Timer(8 * 3334, "us")
    got = uart.decode(line, 300, 5, "even", 1)
    assert [(f["data"], f["parity"], f["stop"]) for f in got] == [(0x13, True, True)]
    assert got[0]["error"] < 0.002
    assert (await c.status())["late"] == 0


@cocotb.test()
async def rx_300(dut):
    c = await listener(dut, 300, 5, "odd")
    await uart.send_any(lambda v: c.set_ui(0, v), [0x15], 300 * 1.03, 5, "odd")
    assert await c.drain(1, 1) == [0x15]
    assert (await c.status())["late"] == 0
