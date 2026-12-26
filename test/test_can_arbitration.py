# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import can
from can import Frame
from test_can import KBIT, begin, heard, result, words


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(pair=[(Frame(0x554, [1]), Frame(0x555, [2])),
                          (Frame(0x123, [3]), Frame(0x123 << 18, [4], ext=True)),
                          (Frame(0x321, [5]), Frame(0x321, remote=True, length=1)),
                          (Frame(0x1555555E, [6], ext=True), Frame(0x1555555F, [7], ext=True))],
                    chip_wins=[0, 1], kbit=[1000, 250])
async def arbitration(dut, pair, chip_wins, kbit):
    c, bus = await begin(dut, KBIT[kbit])
    first = can.Node(bus, kbit * 1000, -0.004)
    rival = can.Node(bus, kbit * 1000, 0.004)
    cocotb.start_soon(first.run())
    cocotb.start_soon(rival.run())
    best, other = pair
    hers, ours = (other, best) if chip_wins else (best, other)
    opening = Frame(0x010, [0xAA] * 8)
    # both wait for one long frame to end, then start together
    first.send(opening)
    await Timer(20e6 / kbit, "ns")
    rival.send(hers)
    await c.push(0, words(ours))
    assert await result(c) == 0
    await heard(c, [opening, hers])
    await Timer(5e6 / kbit, "ns")
    assert first.got == [best, other]
    assert rival.got == [opening, ours] and rival.sent == [hers]
    assert rival.lost == chip_wins
    assert first.errors == [] and rival.errors == []
    assert (await c.status())["late"] == 0
