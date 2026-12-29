# SPDX-License-Identifier: Apache-2.0
"""how long pins take after a clock edge, 0 on our source and real with delays of a layout, see delays.py"""

import random

import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from chip import CLK_PS, asm, fresh
from line import Line

PINS = [f"uio{i}" for i in range(8)] + [f"uo{i}" for i in range(6)]
ARMED = """
        wire in=uio0 ck=uio0 out=uo0
        do 1 { now: d0 }
        do 8 stream { rise: d1 ; fall: d0 }
        pull x, 3               # stays here
"""


def turn(i, name):
    """a thread which moves one pin every 17 clocks or more, and even wires of a bus also let go"""
    ways = "p: dz ; p: d0" if name.startswith("uio") and i % 2 == 0 else "p: dflip ; p: dflip"
    return f"""
t{i}:   wire out={name}
        mov p, {17 + i}
        do 1 {{ now: d0 }}
l{i}:   do 8 stream {{ {ways} }}
        jmp l{i}
"""


def bit(bus, i):
    return lambda: int(bus.value) >> i & 1


@cocotb.test()
async def pins_after_a_clock(dut):
    c = await fresh(dut)
    prog = asm.assemble("".join(turn(i, name) for i, name in enumerate(PINS)), "turn")
    await c.load(prog)
    for i in range(len(PINS)):
        await c.go(prog.labels[f"t{i}"])
    await RisingEdge(dut.clk)
    edge = get_sim_time("ps")
    lines = {}
    for i, name in enumerate(PINS):
        at = int(name[-1])
        if name.startswith("uo"):
            lines["uo", i] = Line(bit(dut.uo_out, at), dut.uo_out)
        elif i % 2:
            lines["uio", i] = Line(bit(dut.uio_out, at), dut.uio_out)
        else:
            lines["uio enable", i] = Line(bit(dut.uio_oe, at), dut.uio_oe)
    for line in lines.values():
        cocotb.start_soon(line.run())
    await c.cycles(1500)
    for bus in ("uo", "uio", "uio enable"):
        took = []
        for (name, i), line in lines.items():
            if name == bus:
                times = line.times[1:]
                assert len(times) > 40, f"{PINS[i]} moved {len(times)} times"
                gaps = {round((b - a) / CLK_PS) for a, b in zip(times, times[1:])}
                assert gaps == {17 + i}, f"{PINS[i]} moved after {gaps} clocks"
                took += [(t - edge) % CLK_PS / 1000 for t in times]
        dut._log.info(f"PINS {bus} {min(took):.2f} to {max(took):.2f} ns")
        assert max(took) < CLK_PS / 2000, "a pin moves after half a clock"


@cocotb.test()
async def answers(dut):
    c = await fresh(dut)
    c.set_uio(0, 0)
    await c.load(asm.assemble(ARMED, "armed"))
    await c.go(0)
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    rnd, took = random.Random(1), []
    await c.cycles(100)
    for i in range(60):
        await Timer(rnd.randrange(400_000, 700_000), "ps")
        c.set_uio(0, ~i & 1)
        at = get_sim_time("ps")
        await Timer(300_000, "ps")
        moved = line.after(at, ~i & 1)
        assert moved, "no answer"
        took.append((moved - at) / 1000)
    dut._log.info(f"ANSWER {min(took):.1f} to {max(took):.1f} ns")
    assert max(took) < 70
