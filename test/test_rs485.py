# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import uart
from chip import CLK_PS, fresh
from line import Line


class Pair:
    """two transceivers on one biased pair, each with receive enable tied to drive enable"""

    def __init__(self, chip, dut):
        self.chip = chip
        self.de, self.di = 0, 1
        self.wire = Line(self.level, dut.uo_out)
        self.clash = False
        cocotb.start_soon(self.run(dut))

    def level(self):
        if self.chip.uo(1):
            return self.chip.uo(0)
        return self.di if self.de else 1

    async def run(self, dut):
        cocotb.start_soon(self.wire.run())
        while True:
            await dut.uo_out.value_change
            self.settle()

    def settle(self):
        self.clash |= bool(self.de and self.chip.uo(1))
        self.chip.set_ui(0, 1 if self.chip.uo(1) else self.level())

    def drive(self, de=None, di=None):
        self.de = self.de if de is None else de
        self.di = self.di if di is None else di
        self.settle()

    async def say(self, data, baud, flaw=None):
        self.drive(1, 1)
        await Timer(round(1e12 / baud), "ps")
        await uart.send_any(lambda v: self.drive(di=v), data, baud, flaw=flaw)
        self.drive(0)


async def node(dut, baud):
    c = await fresh(dut)
    pair = Pair(c, dut)
    de = Line(lambda: c.uo(1), dut.uo_out)
    cocotb.start_soon(de.run())
    await c.run("rs485", BIT=round(1e12 / baud / CLK_PS))
    return c, pair, de


def message(data):
    return data[:-1] + [data[-1] | 0x100]


@cocotb.test()
@cocotb.parametrize(baud=[115200, 1000000, 3000000, 6000000])
async def request_and_reply(dut, baud):
    c, pair, de = await node(dut, baud)
    bit = 1e12 / baud
    start = 0
    for i, off in enumerate((0, 0.03, -0.03)):
        ask = [0x11 * i, 0xFF, 0x00, 0xA5]
        answer = [0x5A, 0xFF, 0x00, 0x80 + i, 0x01]
        await c.push(0, message(ask))
        while de.after(start, 1) is None or c.uo(1):
            await Timer(50, "ns")
        await Timer(round(bit), "ps")   # a quick peer answers one bit after release
        up = de.after(start, 1)
        down = de.after(up, 0)
        got = uart.decode(pair.wire, baud, start=start)
        assert [f["data"] for f in got] == ask and all(f["stop"] for f in got)
        assert got[0]["at"] - up >= 0.9 * bit
        end = got[-1]["at"] + 10 * bit
        assert -CLK_PS <= down - end <= 0.2 * bit + 8 * CLK_PS
        await pair.say(answer, baud * (1 + off))
        assert await c.drain(1, len(answer)) == answer
        start = get_sim_time("ps")
    assert not pair.clash
    assert (await c.status())["late"] == 0


@cocotb.test()
async def waits_for_a_busy_bus(dut):
    baud = 1e6
    c, pair, de = await node(dut, baud)
    talk = cocotb.start_soon(pair.say([0xFF, 0xFF, 0x00, 0xFF, 0x7E], baud))
    await c.push(0, message([0x42]))
    await talk
    over = get_sim_time("ps")
    await Timer(60, "us")
    assert de.after(0, 1) - over > 10e6
    assert [f["data"] for f in uart.decode(pair.wire, baud, start=over)] == [0x42]
    assert await c.pull(1, 6) == [0xFF, 0xFF, 0x00, 0xFF, 0x7E, None]
    assert not pair.clash


@cocotb.test()
async def bad_stop_bit(dut):
    baud = 1e6
    c, pair, _ = await node(dut, baud)
    await pair.say([0x21], baud)
    await pair.say([0x22], baud, "stop")
    await Timer(3, "us")
    pair.drive(1, 0)                    # a dip under half a bit
    await Timer(300, "ns")
    pair.drive(0, 1)
    await Timer(3, "us")
    await pair.say([0x23, 0x24], baud)
    assert await c.pull(1, 4) == [0x21, 0x8022, 0x23, 0x24]
