# SPDX-License-Identifier: Apache-2.0
"""outside dali device, half bit 416.7 us within 10 percent, from iec 62386"""

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from line import Line

TE = 416.667e6      # ps


class Bus:
    """wired and of chip and one outside device, high when idle"""

    def __init__(self, chip, dut, off=0):
        self.chip, self.out, self.te = chip, 1, TE / (1 + off)
        self.line = Line(lambda: self.out & chip.uo(0), dut.uo_out)
        self.own = Line(lambda: chip.uo(0), dut.uo_out)
        cocotb.start_soon(self.own.run())
        cocotb.start_soon(self.follow(dut))

    async def follow(self, dut):
        while True:
            await dut.uo_out.value_change
            self.settle()

    def settle(self):
        self.line.note()
        self.chip.set_ui(0, self.line.levels[-1])

    async def half(self, v, n=1):
        self.out = v
        self.settle()
        await Timer(round(n * self.te), "ps")

    async def send(self, value, bits):
        for b in [1] + [(value >> i) & 1 for i in reversed(range(bits))]:
            await self.half(1 - b)
            await self.half(b)
        await self.half(1, 4)

    async def receive(self, bits, limit_ms):
        """value of a frame, with start and end times in ps"""
        begin = get_sim_time("ps")
        while self.line.levels[-1]:
            await Timer(5, "us")
            assert get_sim_time("ps") - begin < limit_ms * 1e9, "no frame"
        start = self.line.times[-1]
        await Timer(round(start + 0.5 * TE - get_sim_time("ps")), "ps")
        v = 0
        for i in range(bits + 1):
            a = self.line.levels[-1]
            await Timer(round(TE), "ps")
            b = self.line.levels[-1]
            assert a != b, f"no edge inside bit {i}"
            v = v << 1 | b
            await Timer(round(TE), "ps")
        for _ in range(4):
            assert self.line.levels[-1] == 1
            await Timer(round(TE), "ps")
        for t in self.line.between(start, start + round((2 * bits + 1.5) * TE)):
            n = (t - start) / TE
            assert abs(n - round(n)) < 0.1
        assert v >> bits == 1
        return v & (1 << bits) - 1, start, start + (2 * bits + 6) * TE
