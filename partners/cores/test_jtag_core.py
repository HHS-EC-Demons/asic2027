# SPDX-License-Identifier: Apache-2.0
"""our chip as a jtag host beside a jtag port of opencores.org, which has no reset but five ones on tms"""

import os
import random

import cocotb

from chip import ROOT, asm, fresh
from test_jtag import IR, RESET, scan

ID, DEBUG, BYPASS = 0x149511C3, 8, 15
HOSTS = {0.5: ("programs/jtag_host.s", {"HALF": 60}), 3.75: ("programs/jtag_host.s", {"HALF": 8}), 12: ("bench/jtag_fast.s", {})}


async def begin(dut, name, defs, swap=("", "")):
    c = await fresh(dut)
    with open(os.path.join(ROOT, name)) as f:
        text = f.read()
    assert swap[0] in text
    await c.load(asm.assemble(text.replace(*swap) if swap[0] else text, name, defs))
    await c.go(0)
    await c.push(0, [RESET])
    return c


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(mhz=[0.5, 3.75, 12])
async def our_host_works_with_their_port(dut, mhz):
    c, rnd = await begin(dut, *HOSTS[mhz]), random.Random(1)
    behind = rnd.getrandbits(32)
    assert await scan(c, 64, behind) == behind << 32 | ID           # 32 bits of ours follow its id
    head = rnd.getrandbits(8)
    assert await scan(c, 12, BYPASS << 8 | head, IR) == head << 4 | 5
    for n in (17, 100):
        v = rnd.getrandbits(n)
        got = await scan(c, n, v)
        assert got >> 1 == v & (1 << n - 1) - 1, "bypass takes one bit"
    assert await scan(c, 4, DEBUG, IR) == 5
    held = int(dut.held.value)              # a word of a test before
    for _ in range(20):
        v = rnd.getrandbits(32)
        assert await scan(c, 32, v) == held
        assert int(dut.held.value) == v
        held = v
    await c.push(0, [RESET])
    assert await scan(c, 32, 0) == ID
    assert not int(dut.clash.value) and (await c.status())["late"] == 0
    dut._log.info(f"JTAG our host works with their port at {mhz} MHz")


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def reading_late_is_noticed(dut):
    """a host which takes each bit one clock late has to get another id"""
    c = await begin(dut, *HOSTS[0.5], ("do 16 now { p: put c0 ; p: c1 get }", "do 16 now { p: get put c0 ; p: c1 }"))
    assert await scan(c, 32, 0) != ID
