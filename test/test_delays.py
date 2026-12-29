# SPDX-License-Identifier: Apache-2.0
"""how long pins take after a clock edge, 0 on our source and real with delays of a layout, see delays.py"""

import os
import pathlib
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


def turn(i, name, free):
    """a thread which moves one pin every 17 clocks or more, or lets go of a wire and takes this wire again"""
    ways = "p: dz ; p: d0" if free else "p: dflip ; p: dflip"
    return f"""
t{i}:   wire out={name}
        mov p, {17 + i}
        do 1 {{ now: d0 }}
l{i}:   do 8 stream {{ {ways} }}
        jmp l{i}
"""


def bit(bus, i):
    return lambda: int(bus.value) >> i & 1


def layout():
    """ns from a clock edge to a rise and a fall of each pin by one way or two, added up from delays of our layout"""
    if not os.environ.get("CORNER"):
        return {}
    lines = [line.split(",") for line in pathlib.Path(__file__).with_name("pins.csv").read_text().splitlines()]
    return {(pin, level): [float(t) for t in ts.split()] for pin, rise, fall in lines for level, ts in ((1, rise), (0, fall))}


@cocotb.test()
@cocotb.parametrize(odd=[0, 1])
async def pins_after_a_clock(dut, odd):
    c = await fresh(dut)
    free = {name for name in PINS if name.startswith("uio") and int(name[-1]) % 2 == odd}
    prog = asm.assemble("".join(turn(i, name, name in free) for i, name in enumerate(PINS)), "turn")
    await c.load(prog)
    for i in range(len(PINS)):
        await c.go(prog.labels[f"t{i}"])
    await RisingEdge(dut.clk)
    edge = get_sim_time("ps")
    lines = {}
    for i, name in enumerate(PINS):
        bus = "uio_oe" if name in free else name[:-1] + "_out"
        lines[f"{bus}[{name[-1]}]"] = i, Line(bit(getattr(dut, bus), int(name[-1])), getattr(dut, bus))
    for _, line in lines.values():
        cocotb.start_soon(line.run())
    await c.cycles(1500)
    want, took, off, lost = layout(), {}, [], []
    for pin, (i, line) in lines.items():
        times = line.times[1:]
        assert len(times) > 40, f"{pin} moved {len(times)} times"
        gaps = {round((b - a) / CLK_PS) for a, b in zip(times[::2], times[2::2])}
        assert gaps == {2 * (17 + i)}, f"{pin} moved after {gaps} clocks"
        for t, level in zip(times, line.levels[1:]):
            ns = (t - edge) % CLK_PS / 1000
            took.setdefault(pin.split("[")[0], []).append(ns)
            if (pin, level) in want:
                off.append((min(abs(ns - t) for t in want[pin, level]), pin))
            elif want and pin not in lost:
                lost.append(pin)
    for bus, ns in took.items():
        dut._log.info(f"PINS {bus} {min(ns):.3f} to {max(ns):.3f} ns")
        assert max(ns) < CLK_PS / 2000, "a pin moves after half a clock"
    if want:
        most, pin = max(off)
        dut._log.info(f"SUMS {len(lines) - len(lost)} pins, {len(off)} edges at most {most:.3f} ns from delays of our layout added up, "
                      f"worst {pin}, no sum for {' '.join(lost) or 'none'}")
        assert most < 0.005, "a delay of our layout got lost"
        assert not lost, "a pin has no sum"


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
