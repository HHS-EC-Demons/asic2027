# SPDX-License-Identifier: Apache-2.0

import cocotb

import onewire
from test_onewire import dev, find, setup, words


@cocotb.test()
async def search_slow(dut):
    # one device at each end of every timing range
    a, b = onewire.rom(0x28, 0x5A17C3), onewire.rom(0x28, 0x5A17C1)
    c, _, out, devs = await setup(dut, dev(a, onewire.SLOW_EARLY), dev(b, onewire.SLOW_LATE))
    assert await find(c, 2) == {tuple(words(r)): 1 for r in (a, b)}
    assert [d.picked for d in devs] == [1, 1]
    onewire.check_slots(out.pulses(0), "slow")
    assert (await c.status())["late"] == 0
