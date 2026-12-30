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

    async def i2c(self):
        r, bus = random.Random(4), OpenBus(self.b, 0, 1)
        ctrl, regs = i2c.Controller(bus, 400), [0] * 16
        await self.c.write(0, regs)
        while self.more():
            at, data = r.randrange(16), [r.getrandbits(8) for _ in range(3)]
            await ctrl.start()
            for v in [0xA0, at] + data:
                assert await ctrl.write(v)
            await ctrl.stop()
            for i, v in enumerate(data):
                regs[(at + i) % 16] = v
            at = r.randrange(16)
            await ctrl.start()
            assert await ctrl.write(0xA0) and await ctrl.write(at)
            await ctrl.start()
            assert await ctrl.write(0xA1)
            assert [await ctrl.read(i < 3) for i in range(4)] == [regs[(at + i) % 16] for i in range(4)]
            await ctrl.stop()
            self.did("i2c bytes", 11)
        assert await self.c.read(0, 16) == regs

    async def ps2(self):
        r, h = random.Random(5), ps2.Host(self.b)
        while self.more():
            keys = [r.getrandbits(8) for _ in range(2)]
            await self.c.push(4, keys)
            assert [await h.receive() for _ in keys] == keys
            await Timer(60, "us")
            v = r.getrandbits(8)
            assert await h.send(v)
            assert await self.pulled(5, 1) == [v]
            await Timer(60, "us")
            self.did("ps/2 bytes", 3)

    async def swd(self):
        r, p = random.Random(6), swd.Probe(Seat(self.b, {swd.CLK: 4, swd.DIO: 5}), 0.8)
        await p.switch()
        assert await p.get(0, 0) == (1, 0x2BA01477)
        while self.more():
            i, v = r.randrange(4), r.getrandbits(32)
            assert await p.put(1, i * 4, v) == 1
            assert (await p.get(1, i * 4))[0] == 1
            assert await p.get(0, 12) == (1, v)
            self.did("swd transfers", 3)

    async def jtag(self):
        r = random.Random(7)
        j = jtag.Controller(Seat(self.b, {jtag.TMS: 6, jtag.TDI: 7, jtag.TDO: UO + 4, jtag.TCK: UI + 4}), 0.5)
        await j.reset()
        assert await j.dr(0, 32) == 0x4BA09477
        old = None
        while self.more():
            v = r.getrandbits(32)
            assert await j.ir(8, 4) == 1
            got = await j.dr(v, 32)
            assert old is None or got == old
            old = v
            self.did("jtag scans", 2)
        lo, hi = await self.c.read(72, 2)
        assert hi << 16 | lo == old

    async def strip(self):
        r, out, frames = random.Random(8), trace_uo(self.c, 5), []
        while self.more():
            f = [r.getrandbits(8) for _ in range(3 * LEDS)]
            await self.c.write(76, [f[i] << 8 | f[i + 1] for i in range(0, len(f), 2)])
            await self.c.push(6, [len(f)])
            assert await self.pulled(7, 1) == [0]
            frames.append(f)
        await Timer(20, "us")
        assert [leds.to_bytes(f) for f in leds.decode(out, "ws2812b")] == frames
        self.did("led colours", len(frames) * LEDS)

    async def knob(self):
        """a motor turns both ways, at up to 100,000 edges a second"""
        r, at, turns = random.Random(9), 0, [(0, 0), (1, 0), (1, 1), (0, 1)]
        await self.c.write(16, [0, 0])
        while self.more():
            way = r.choice((1, -1))
            for _ in range(r.randrange(5, 40)):
                at += way
                for w, v in enumerate(turns[at % 4]):
                    self.b.drive(UI + w, v, "motor")
                await Timer(r.randrange(10000, 14000), "ns")
                self.did("motor edges")
            assert await self.c.read(16, 2) == [at & 0xFFFF, 0]


class OpenBus:
    """two open drain wires as i2c.Controller uses these"""

    def __init__(self, board, scl, sda):
        self.b, self.wires = board, (scl, sda)

    scl = property(lambda s: s.b.level[s.wires[0]])
    sda = property(lambda s: s.b.level[s.wires[1]])

    def drive(self, who, scl=None, sda=None):
        for w, v in zip(self.wires, (scl, sda)):
            if v is not None:
                self.b.drive(w, None if v else 0, who)


async def film(b, start, first=600, last=800):
    """prints levels of all 19 wires at each change, for a figure"""
    out = []
    await Timer(first, "us")
    while now() < start + last * 1_000_000:
        out.append(f"{(now() - start) // 1000}:{sum(b.level[w] << i for i, w in enumerate([*range(14), *range(UI, UI + 5)])):x}")
        await First(*(b.moved[w].wait() for w in [*range(14), *range(UI, UI + 5)]))
    print("WAVES " + " ".join(out))


@cocotb.test()
async def eight_protocols(dut):
    c = await fresh(dut)
    share(c)
    b = Board(c)
    for w, v in {UI: 0, UI + 1: 0, UI + 2: 1, UI + 3: 0, UI + 4: 1, 4: 1, 6: 1, 7: 1}.items():
        b.drive(w, v, "rest")
    cocotb.start_soon(b.run())
    await Timer(1, "us")
    size = await start_all(c, *PROGRAMS)
    for w in range(32):
        b.held[w].pop("rest", None)
    alive = (await c.status())["alive"]
    assert alive == 0x3FFF, f"{bin(alive).count('1')} of 14 threads run"
    start = now()
    t = Talks(c, b, start + 5_000_000_000)
    for w, v in {UI: 0, UI + 1: 0, UI + 2: 1, UI + 3: 0}.items():
        b.drive(w, v, {0: "motor", 1: "motor", 2: "uart", 3: "spi"}[w - UI])
    tasks = [cocotb.start_soon(f()) for f in (t.uart_out, t.uart_in, t.spi, t.i2c, t.ps2, t.swd, t.jtag, t.strip, t.knob)]
    await film(b, start)
    for task in tasks:
        await task
    print(f"TOGETHER {size} instructions, {(now() - start) / 1e9:.2f} ms, " + ", ".join(f"{n} {k}" for k, n in t.count.items()))
    s = await c.status()
    assert s["late"] == 0 and not b.clashes, (s, b.clashes[:3])
    assert s["alive"] == 0x3FFF
