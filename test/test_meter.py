# SPDX-License-Identifier: Apache-2.0

import cocotb

from chip import CLK_PS, fresh
from pulse import collect, us


@cocotb.test()
async def frequency_and_duty(dut):
    c = await fresh(dut)
    c.set_ui(0, 0)
    await c.run("meter")
    clock = CLK_PS / 1e6
    # 1 MHz, 38 kHz, 1 kHz and 100 Hz, then waits just around 32768 and 65536 clocks
    waves = [(0.3, 0.7), (8.8, 17.5), (500, 500), (1500, 8500)]
    waves += [(32768 * clock + d, 65536 * clock - d) for d in (-0.6, -0.2, 0, 0.03, 0.4, 0.7)]
    for high, low in waves:

        async def wave():
            while True:
                c.set_ui(0, 1)
                await us(high)
                c.set_ui(0, 0)
                await us(low)

        job = cocotb.start_soon(wave())
        await c.push(0, [1])
        a = await collect(c, 1, 4)
        job.cancel()
        c.set_ui(0, 0)
        got = [(a[0] | a[1] << 16) * clock, (a[2] | a[3] << 16) * clock]
        # one clock from each edge, or half a us if an edge meets end of a lap
        slack = 0.55 if 540 < high < 550 else 0.034
        assert abs(got[0] - high) <= slack, f"high for {high} us gave {got[0]}"
        assert abs(got[1] - low) <= slack, f"low for {low} us gave {got[1]}"
        await us(5)
    assert (await c.status())["late"] == 0
