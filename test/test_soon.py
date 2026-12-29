# SPDX-License-Identifier: Apache-2.0
"""how many bits of an unknown uart pass before one guess is left, beside a best possible listener"""

import random
import statistics

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

import uart
from chip import CLK_PS, GATES, fresh

RATES = {921600: 65, 460800: 130, 230400: 260, 115200: 521, 57600: 1042, 38400: 1563, 19200: 3125, 9600: 6250}
OFF = 0.25                      # an edge may lie a quarter of a bit away from its place, as our program allows


def edges(data, bit):
    """times and levels of a message which begins at 0"""
    out, level, t = [], 1, 0
    for b in data:
        for v in [0, *(b >> i & 1 for i in range(8)), 1]:
            if v != level:
                out.append((t, v))
                level = v
            t += bit
    return out


def ends(wave, bit):
    """when no message with bits this long fits any more, for a listener which sees every edge at once"""
    begin, last, level = None, 0, 1
    for t, v in wave:
        if begin is not None:
            at = (t - begin) / bit
            if at > 9 + OFF and not level:      # a stop bit is high
                return begin + (9 + OFF) * bit
            if at >= 10 - OFF and level:        # a whole byte, so a next one may begin
                begin = None
            elif abs(at - round(at)) > OFF or round(at) in (0, last) or round(at) > 9:
                return t
            else:
                last = round(at)
        if begin is None and not v:
            begin, last = t, 0
        level = v
    return None


def best(data, baud):
    """bits until every other rate is impossible"""
    bit = 1e12 / baud
    others = [ends(edges(data, bit), 2 * (n // 2) * CLK_PS) for b, n in RATES.items() if b != baud]
    return None if None in others else max(others) / bit


def middle(v):
    v = sorted(v)
    return f"{statistics.median(v):.1f} {v[int(.9 * len(v))]:.1f} {v[-1]:.1f}"


def some(baud):
    """first bytes, fewer of these where bits are long"""
    return range(0, 256, 1 if baud > 300000 else 2 if baud > 100000 else 8 if baud > 30000 else 16 if baud > 10000 else 32)


@cocotb.test(skip=GATES)
@cocotb.parametrize((("prog", "baud"), [("uart_soon", b) for b in RATES] + [("uart_guess", b) for b in list(RATES)[:4]]))
async def first_bytes(dut, prog, baud):
    """each first byte with 13 random ones behind"""
    c = await fresh(dut)
    await c.run(prog)
    bit = 1e12 / baud
    core = dut.user_project.u_core
    ideal, ours = [], []
    for first in some(baud):
        rng = random.Random(first)
        data = [first] + [rng.randrange(256) for _ in range(13)]
        known = best(data, baud)
        assert known, f"another rate fits all 14 bytes behind {first}"
        assert (await c.status())["alive"] == 0xFF
        start = get_sim_time("ps")
        sent = cocotb.start_soon(uart.send(lambda v: c.set_ui(0, v), data, baud))
        while not int(core.solo.value) & int(core.alive.value):
            assert get_sim_time("ps") - start < 140 * bit, f"still more than one guess after 14 bytes behind {first}"
            await First(core.solo.value_change, core.alive.value_change, Timer(round(20 * bit), "ps"))
        ideal.append(known)
        ours.append((get_sim_time("ps") - start) / bit)
        if first % (64 if baud > 30000 else 256):       # one guess is left, so its rate tells enough
            slot = int(core.alive.value).bit_length() - 1
            assert await c.reg(slot, 3) == [RATES[baud] // 2]
            sent.cancel()
            c.set_ui(0, 1)
        else:
            await sent
            assert await c.drain(1, 15) == [RATES[baud] // 2] + data
        await c.stop()
        for q in (1, 2):
            while (await c.pull(q))[0] is not None:
                pass
        await c.go(0)
    late = statistics.median(a - b for a, b in zip(ours, ideal))
    cocotb.log.info(f"SOON {prog} {baud} messages {len(ours)} best {middle(ideal)} ours {middle(ours)} later {late:.1f}")
