# SPDX-License-Identifier: Apache-2.0
"""modbus rtu client on an rs-485 bus, from modbus over serial line 1.02"""

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import uart
from chip import CLK_PS, fresh
from line import Line


def crc(data):
    v = 0xFFFF
    for b in data:
        v ^= b
        for _ in range(8):
            v = v >> 1 ^ (0xA001 if v & 1 else 0)
    return [v & 255, v >> 8]


def be(*words):
    return [b for w in words for b in (w >> 8, w & 255)]


class Client:
    def __init__(self, chip, dut, baud, off=0):
        self.c, self.baud, self.rate = chip, baud, baud * (1 + off)
        self.silence = 3.5 * 11e6 / baud if baud <= 19200 else 1750     # us
        self.bus = Line(lambda: chip.uo(0) if chip.uo(1) else 1, dut.uo_out)
        self.de = Line(lambda: chip.uo(1), dut.uo_out)
        cocotb.start_soon(self.bus.run())
        cocotb.start_soon(self.de.run())

    async def us(self, n):
        await Timer(round(n * 1e6), "ps")

    async def send(self, data, flaw=None):
        assert not self.c.uo(1), "chip still drives"
        await uart.send_any(lambda v: self.c.set_ui(0, v), data, self.rate, 8, "even", 1, flaw)
        self.end = get_sim_time("ps")

    async def ask(self, body, answer):
        """send a body with its crc, then expect an answer body, or none"""
        await self.send(body + crc(body))
        chars = len(answer) + 2 if answer else 0
        await self.us(self.silence + chars * 11.6e6 / self.baud + 100)
        got = uart.decode(self.bus, self.baud, 8, "even", 1, self.end)
        if not answer:
            assert got == [] and self.de.after(self.end, 1) is None
            return
        assert [f["data"] for f in got] == answer + crc(answer)
        assert all(f["parity"] and f["stop"] for f in got)
        assert all(f["spare"] < 1.5 * 11 for f in got[:-1])
        bit = 1e12 / self.baud
        up = self.de.after(self.end, 1)
        down = self.de.after(up, 0)
        assert up - self.end >= 0.99 * self.silence * 1e6 and got[0]["at"] - up >= 0.9 * bit
        assert 0 <= down - (got[-1]["at"] + 11 * bit) + CLK_PS * 11 < 0.5 * bit
        await self.us(self.silence)


async def setup(dut, baud, off=0):
    c = await fresh(dut)
    await c.run("modbus", BIT=round(1e12 / baud / CLK_PS))
    await c.write(0, [0x1000 + i for i in range(64)])
    client = Client(c, dut, baud, off)
    await client.us(client.silence)
    return c, client


@cocotb.test()
async def reads_and_writes(dut):
    c, m = await setup(dut, 115200)
    await m.ask([17, 3] + be(62, 2), [17, 3, 4] + be(0x103E, 0x103F))
    await m.ask([17, 6] + be(9, 0xBEEF), [17, 6] + be(9, 0xBEEF))
    await m.ask([17, 16] + be(10, 2) + [4] + be(0x00FF, 0xA55A), [17, 16] + be(10, 2))
    assert await c.read(8, 5) == [0x1008, 0xBEEF, 0x00FF, 0xA55A, 0x100C]
    await m.ask([0, 6] + be(1, 0x7777), [])                 # broadcast
    assert await c.read(0, 3) == [0x1000, 0x7777, 0x1002]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def exceptions(dut):
    c, m = await setup(dut, 115200)
    await m.ask([17, 4] + be(0, 1), [17, 0x84, 1])
    await m.ask([17, 3] + be(63, 2), [17, 0x83, 2])
    await m.ask([17, 6] + be(64, 1), [17, 0x86, 2])
    await m.ask([17, 3] + be(0, 0), [17, 0x83, 3])
    await m.ask([17, 16] + be(0, 1) + [3] + be(5), [17, 0x90, 3])
    assert await c.read(0) == [0x1000]


@cocotb.test()
async def keeps_quiet(dut):
    c, m = await setup(dut, 115200)
    good = [17, 6] + be(2, 0x1234)
    await m.ask([18, 6] + be(2, 0x1234), [])                # another device
    for spoil in ("crc", "gap", "parity"):
        frame = good + crc(good)
        if spoil == "crc":
            frame[-1] ^= 0x10
        await m.send(frame[:4])
        if spoil == "gap":
            await m.us(900)                                 # over 1.5 characters
        await m.send(frame[4:5], "parity" if spoil == "parity" else None)
        await m.send(frame[5:])
        await m.us(m.silence + 300)
        assert m.de.after(m.end, 1) is None
    assert await c.read(2) == [0x1002]
    frame = good + crc(good)
    await m.send(frame[:4])
    await m.us(600)                                         # under 1.5 characters
    await m.send(frame[4:])
    await m.us(m.silence + 1200)
    assert await c.read(2) == [0x1234]
