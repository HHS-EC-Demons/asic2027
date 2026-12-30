# SPDX-License-Identifier: Apache-2.0
"""one chip speaks eight protocols at once, each with an outside device which keeps its own time

These nine programs fill all 14 threads, all 19 wires, all 8 queues and all 4 nets.
"""

import random

import cocotb
from cocotb.triggers import Event, First, Timer

import i2c
import jtag
import leds
import ps2
import swd
import uart
from board import UI, UO, Board, Seat, now
from chip import fresh
from line import Line
from pulse import start_all, trace_uo

LEDS = 34
PROGRAMS = [
    ("uart_tx", {}, {}),
    ("uart_rx", {"ui0": "ui2"}, {}),
    ("spi_ctrl", {"uio0": "uo3", "uio1": "uo2", "uio2": "ui3", "uio3": "uo1", 0: 2, 1: 3}, {}),
    ("i2c_regs", {"uio2": "uio0", "uio3": "uio1"}, {}),
    ("ps2_device", {0: 4, 1: 5}, {"BOX": 70}),
    ("swd_target", {"uio2": "uio4", "uio3": "uio5"}, {"LO": 36, "HI": 52, "ACK": 68}),
    ("jtag_tap", {"uio0": "uio6", "uio1": "uio7", "uio2": "uo4", "uio3": "ui4", "net0": "net2"}, {"REG": 72}),
    ("ws2812_tx", {"uo0": "uo5", "net0": "net3", 0: 6, 1: 7}, {"FRAME": 76}),
    ("quadrature", {}, {"POS": 16, "MISSED": 17, "MOVE": 20}),
]


def share(c):
    """frames of several devices follow each other on one host port"""
    frame, free, busy = c.frame, Event(), []

    async def one(*a, **k):
        while busy:
            await free.wait()
        busy.append(1)
        try:
            return await frame(*a, **k)
        finally:
            busy.pop()
            free.set()
            free.clear()
    c.frame = one


class Talks:
    """one task for each device, which goes on until time is up and then finishes its message"""

    def __init__(self, c, b, end):
        self.c, self.b, self.end = c, b, end
        self.count = {}

    def more(self):
        return now() < self.end

    def did(self, what, n=1):
        self.count[what] = self.count.get(what, 0) + n

    async def pulled(self, q, n):
        """n words from a queue, without filling our host port"""
        out = []
        while len(out) < n:
            v = (await self.c.pull(q))[0]
            if v is None:
                await Timer(20, "us")
            else:
                out.append(v)
        return out

    async def uart_out(self):
        r, line, sent = random.Random(1), Line(lambda: self.c.uo(0), self.c.dut.uo_out), []
        cocotb.start_soon(line.run())
        while self.more():
            words = [r.getrandbits(8) for _ in range(4)]
            await uart.feed(self.c, 0, words)
            sent += words
            await Timer(150, "us")
        await Timer(1800, "us")                 # 16 bytes may still wait in a queue
        got = uart.decode(line, 115200)
        assert [f["data"] for f in got] == sent and all(f["stop"] for f in got)
        assert max(f["error"] for f in got) < 0.02
        self.did("uart bytes sent", len(sent))

    async def uart_in(self):
        r = random.Random(2)
        while self.more():
            data = [r.getrandbits(8) for _ in range(8)]
            await uart.send(lambda v: self.b.drive(UI + 2, v, "uart"), data, 115200 * 1.02)
            assert await self.pulled(1, 8) == data
            self.did("uart bytes heard", 8)

    async def spi_part(self, heard, cs=UO + 3, sck=UO + 1, mosi=UO + 2, miso=UI + 3):
        """mode 0, answers each byte with last one it heard, turned over"""
        b = self.b
        while True:
            await b.fall(cs)
            out, bits = 0x5A, []
            b.drive(miso, out >> 7, "spi")
            while not b.level[cs]:
                await First(b.moved[sck].wait(), b.moved[cs].wait())
                if b.level[cs]:
                    break
                if b.level[sck]:
                    b.still(mosi, 100)
                    bits.append(b.level[mosi])
                    continue
                if len(bits) == 8:
                    heard.append(int("".join(map(str, bits)), 2))
                    out, bits = heard[-1] ^ 0xFF, []
                b.drive(miso, out >> (7 - len(bits)) & 1, "spi")
            assert len(bits) in (0, 8), "a frame ends inside a byte"

    async def spi(self):
        r, heard = random.Random(3), []
        cocotb.start_soon(self.spi_part(heard))
        while self.more():
            data = [r.getrandbits(8) for _ in range(6)]
            heard.clear()
            await self.c.push(2, [v | (i == 5) << 8 for i, v in enumerate(data)])
            assert await self.pulled(3, 6) == [0x5A] + [v ^ 0xFF for v in data[:-1]]
            assert heard == data
            self.did("spi bytes each way", 6)
