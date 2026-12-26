# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import can
from test_can import EXT, KBIT, STD, begin, give, result


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.01, 0.01])
async def sends(dut, kbit, error):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000, error)
    cocotb.start_soon(node.run())
    frames = sorted(STD + EXT, key=lambda f: f.remote) if kbit > 250 else [STD[0], EXT[3]]
    for f in frames:
        await give(c, f)
        assert await result(c) == 0
    await Timer(5e6 / kbit, "ns")
    assert node.got == frames and node.errors == []
    assert await c.pull(1) == [None], "own frames must not come back"
    assert (await c.status())["late"] == 0
