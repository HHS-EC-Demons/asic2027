# SPDX-License-Identifier: Apache-2.0
"""our chip beside a usb host and a usb device of opencores.org, both at bit level, with our software for their registers"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Lock, RisingEdge, Timer

from chip import fresh
from test_usb import CONFIG, DEVICE, KEYS
from test_usb_host import ASKED, REPORT, REPORTS, setup_steps
from test_usb_host import CONFIG as MOUSE_CONFIG
from test_usb_host import MOUSE

SETUP, IN, OUT0, OUT1 = range(4)
BAD, NAK, STALL, ACK, ODD = 0x0F, 0x10, 0x20, 0x40, 0x80       # bits of a transaction's status


class Registers:
    """an 8 bit wishbone bus to one of both"""

    def __init__(self, dut, who, turn):
        self.dut, self.turn = dut, turn
        self.strobe, self.data, self.ack = (getattr(dut, f"{who}_{name}") for name in ("stb", "data", "ack"))
        self.strobe.value = 0

    async def cycle(self, at, we, give=0):
        d = self.dut
        async with self.turn:
            await RisingEdge(d.other_clk)
            d.at.value, d.we.value, d.give.value, self.strobe.value = at, we, give, 1
            while True:
                await RisingEdge(d.other_clk)
                if int(self.ack.value):
                    v = 0 if we else int(self.data.value)
                    self.strobe.value = 0
                    await RisingEdge(d.other_clk)
                    return v

    async def write(self, at, *values):
        for v in values:
            await self.cycle(at, 1, v)

    async def read(self, at):
        return await self.cycle(at, 0)

    async def bytes(self, at):
        """all bytes which lie in a buffer"""
        n = await self.read(at + 2) << 8 | await self.read(at + 3)
        return [await self.read(at) for _ in range(n)]


class Host(Registers):
    """a driver for their host"""

    def __init__(self, dut, full):
        super().__init__(dut, "host", Lock())
        self.line = 0x18 if full else 0
        self.want = 2 if full else 1

    async def found(self):
        for _ in range(400):
            if await self.read(0x0E) == self.want:
                return
            await Timer(1, "us")
        raise AssertionError("no device of this speed")

    async def start(self):
        await self.write(0xE0, 1)           # host mode
        await self.write(2, self.line)
        await self.found()
        await self.reset()

    async def reset(self):
        await self.write(3, 0)
        await self.write(2, self.line | 4)  # both wires low
        await Timer(60, "us")
        await self.write(2, self.line)
        await self.found()
        await self.write(3, 1)              # a start of frame or a keep alive each ms, but a resume of 20 ms comes first
        await Timer(20, "ms")
        for _ in range(2):                  # a second one comes only after this resume is over
            await self.write(8, 8)
            while not await self.read(8) & 8:
                await Timer(10, "us")

    async def go(self, kind, addr, end, data=(), damaged=False):
        """one transaction, gives its status and bytes read"""
        await self.write(0x24, 1)
        await self.write(0x34, 1)
        await Timer(200, "ns")
        await self.write(0x30, *data)
        for at, v in (4, addr), (5, end), (1, kind), (8, 1), (0, 1):
            await self.write(at, v)
        for _ in range(3000):
            if await self.read(8) & 1:
                break
            await Timer(1, "us")
        else:
            raise AssertionError("this host did not finish")
        await Timer(200, "ns")
        status = await self.read(10)
        assert bool(status & BAD) == damaged, f"status {status:02x} after kind {kind}"
        return status, await self.bytes(0x20)

    async def patient(self, *args):
        for _ in range(50):
            status, got = await self.go(*args)
            if not status & NAK:
                return status, got
            await Timer(20, "us")
        raise AssertionError("busy for ever")

    async def control(self, addr, setup, out=None):
        """bytes read, or none if our device stalls"""
        status, _ = await self.go(SETUP, addr, 0, setup)
        assert status & ACK
        length, got, odd = setup[6] | setup[7] << 8, [], ODD
        if out:
            status, _ = await self.patient(OUT1, addr, 0, out)
            assert status & ACK
        elif length:
            while len(got) < length:
                status, part = await self.patient(IN, addr, 0)
                if status & STALL:
                    return None
                assert status & ODD == odd, "data out of turn"
                odd ^= ODD
                got += part
                if len(part) < 8:
                    break
            status, _ = await self.patient(OUT1, addr, 0)
            assert status & ACK
            return got
        status, part = await self.patient(IN, addr, 0)
        if status & STALL:
            return None
        assert status & ODD and not part
        return got


async def begin(dut, error, full, ours):
    dut.ours.value, dut.full.value, dut.power.value = ours, int(full), 0
    for wire in (dut.host_stb, dut.part_stb, dut.we, dut.at, dut.give):
        wire.value = 0
    dut.other_rst.value = 1
    cocotb.start_soon(Clock(dut.other_clk, 2 * round(10416.7 * (1 + error)), "ps").start())     # 48 MHz
    c = await fresh(dut)
    await c.frame(10, addr=0, words=[0x14, 0])
    dut.other_rst.value = 0
    await Timer(1, "us")
    return c


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(full=[False, True], error=[-0.0025, 0.0025])
async def their_host_finds_our_keyboard(dut, full, error):
    c = await begin(dut, error, full, ours=1)
    host = Host(dut, full)
    await c.run("usb_fs_kbd" if full else "usb_kbd")
    await host.start()
    assert await host.control(0, [0x80, 6, 0, 1, 0, 0, 8, 0]) == list(DEVICE[:8])
    assert await host.control(0, [0, 5, 9, 0, 0, 0, 0, 0]) == []
    assert await host.control(9, [0x80, 6, 0, 1, 0, 0, 18, 0]) == list(DEVICE)
    assert await host.control(9, [0x80, 6, 0, 2, 0, 0, 255, 0]) == list(CONFIG)
    assert await host.control(9, [0x80, 6, 0, 3, 0, 0, 255, 0]) is None, "no text to give, so our keyboard has to stall"
    assert await host.control(9, [0x00, 9, 1, 0, 0, 0, 0, 0]) == []
    assert await host.control(9, [0x81, 6, 0, 0x22, 0, 0, 63, 0]) == list(KEYS)
    assert await host.control(9, [0x21, 9, 0, 2, 0, 0, 1, 0], out=[2]) == []
    assert await c.drain(1, 1) == [2]
    odd = 0
    for report in ([2, 0, 0x0B, 0, 0, 0, 0, 0], [0] * 8, [0xFF] * 8, [0, 0, 4, 5, 6, 7, 8, 9]):
        assert (await host.go(IN, 9, 1))[0] & NAK, "nothing was typed"
        await c.push(0, report)
        await Timer(20, "us")
        status, got = await host.go(IN, 9, 1)
        assert (status & ODD, got) == (odd, report)
        odd ^= ODD
    assert not int(dut.clash.value) and (await c.status())["late"] == 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def another_check_gets_no_answer(dut):
    c = await begin(dut, 0.0, False, ours=1)
    host = Host(dut, False)
    await c.run("usb_kbd")
    await host.start()
    ask = [0x80, 6, 0, 1, 0, 0, 8, 0]
    assert await host.control(0, ask) == list(DEVICE[:8])
    await c.frame(10, addr=0, words=[0x12, 0])          # our chip checks with another polynomial from here on
    for _ in range(3):
        await host.go(SETUP, 0, 0, ask, damaged=True)


class Mouse(Registers):
    """firmware of a low speed mouse on their device"""

    def __init__(self, dut, refuse=()):
        super().__init__(dut, "part", Lock())
        self.asked, self.reports, self.addr = [], [], None
        self.refuse = refuse                # type and request of each request it stalls

    async def answer(self, at, fifo, data, odd, no=False):
        """gives one packet, tells which kind of transaction took place and its status"""
        await self.write(fifo + 0x14, 1)
        await self.write(fifo + 4, 1)
        await Timer(200, "ns")
        await self.write(fifo + 0x10, *data)
        await self.write(at, 3 | odd << 2 | no << 3)
        while await self.read(at) & 2:
            await Timer(1, "us")
        await Timer(200, "ns")
        return await self.read(at + 2), await self.read(at + 1)

    async def endpoint0(self):
        left, odd, addr, no = [], 0, None, False
        while True:
            kind, status = await self.answer(0x40, 0x60, left[:8], odd, no)
            if status & BAD:
                continue
            if kind == SETUP:
                ask = await self.bytes(0x60)
                assert len(ask) == 8, ask
                self.asked.append(bytes(ask).hex())
                left, odd, no = [], 1, ask[:2] in self.refuse
                if ask[:2] == [0x80, 6]:
                    left = list({1: MOUSE, 2: MOUSE_CONFIG}[ask[3]][:ask[6] | ask[7] << 8])
                addr = ask[2] if ask[:2] == [0, 5] else None
            elif status & STALL:
                no = False
            elif kind == IN and status & ACK:
                left, odd = left[8:], odd ^ 1
                if addr is not None:
                    await self.write(0x54, addr)
                    addr = None

    async def endpoint1(self):
        odd = 0
        while True:
            while not self.reports:
                await Timer(10, "us")
            kind, status = await self.answer(0x44, 0x80, self.reports[0], odd)
            if kind == IN and status & ACK and not status & BAD:
                self.reports.pop(0)
                odd ^= 1


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(error=[-0.0025, 0.0025], refuses=[0, 1])
async def our_host_finds_their_device(dut, error, refuses):
    """also a mouse which refuses to choose a protocol or an idle time"""
    c = await begin(dut, error, False, ours=0)
    mouse = Mouse(dut, [[0x21, 0x0B], [0x21, 0x0A]] if refuses else [])
    await c.run("usb_host", ATTACH=3000, RESET=1, REST=1, EVERY=1)
    await Timer(50, "us")
    dut.power.value = 1
    await mouse.write(0x50, 0x41)           # low speed, connected
    cocotb.start_soon(mouse.endpoint0())
    cocotb.start_soon(mouse.endpoint1())
    mouse.reports += [list(r) for r in REPORTS]
    want = setup_steps() + [v for r in REPORTS for v in [*r, REPORT]]
    assert await c.drain(1, len(want), 8000) == want, mouse.asked
    assert mouse.asked == ASKED
    assert not int(dut.clash.value) and (await c.status())["late"] == 0
