# SPDX-License-Identifier: Apache-2.0
"""can, usb and ethernet, each beside other contest protocols on one chip, as three plans of programs/ say

Each partner outside is a model which keeps its own time. A seed picks all words, rates and rests. More words behind a seed plant a
fault, so a test has to fail with "1 poly", where one bit of each polynomial is wrong, and with "1 can.BIT=60", "1 usb_kbd.TURN=110"
or "1 ping.LEAD=40", which ask more of a program than it can do beside all others.
"""

import os
import random

import cocotb
from cocotb.triggers import Timer

import can
import eth
import i2c
import i2c_bus
import jtag
import ping
import ps2
import swd
import uart
import usb
from board import UI, UO, Board, Seat, now
from chip import MHZ, ROOT, fresh
from line import Line
from pulse import join, start_all
from test_can import words
from test_together import OpenBus, Talks, share
from usb import DATA0, DATA1, NAK

SEED, *PLANT = (os.environ.get("FUZZ_SEED") or "1").split()
START, STOP, READ, NACK = 0x100, 0x200, 0x400, 0x800        # i2c_ctrl
IR, RESET = 0x4000, 0x8000                                  # jtag_host
AP, GET, SWITCH = 1, 2, 0x200                               # swd_host


def rng(what):
    return random.Random(f"{SEED} {what}")


def some(r, n):
    return [r.getrandbits(8) for _ in range(n)]


class Plan:
    """a plan of programs/, whose wires and queues still go by names a program gives these"""

    def __init__(self, name):
        with open(os.path.join(ROOT, "programs", name + ".txt")) as f:
            self.parts = join.plan(f.read())
        self.swaps = {n: swaps for n, swaps, _ in self.parts}
        self.own = {n: own for n, _, own in self.parts}
        for program, _, change in (word.partition(".") for word in PLANT):
            if program in self.own:
                name, v = change.split("=")
                self.own[program][name] = int(v)
        self.threads = sum(u["threads"] for u in join.join(self.parts)[1])

    def wire(self, program, name):
        new = self.swaps[program].get(name, name)
        return {"uio": 0, "uo": UO, "ui": UI}[new[:-1]] + int(new[-1])

    def queue(self, program, n):
        return self.swaps[program].get(n, n)


class Shared:
    """words which partners write and read, where a read beside a write may still give what was there before"""

    def __init__(self, first):
        self.log = [[[0, 0, v]] for v in first]     # begin and end of each write, and its value

    def begin(self, i, v):
        self.log[i].append([now(), None, v])

    def end(self, i):
        self.log[i][-1][1] = now()

    def check(self, i, v, since):
        """did a read which began then find a right value"""
        last = max(k for k, (_, end, _) in enumerate(self.log[i]) if end is not None and end <= since)
        assert v in [w for *_, w in self.log[i][last:]], f"word {i} gives {v:x}, {self.log[i][last:]}"


class Mix(Talks):
    """a task for each partner, which goes on until time is up and then finishes its message"""

    def __init__(self, c, b, plan):
        super().__init__(c, b, 0)
        self.plan, self.late, self.over = plan, 0, False
        self.wish, self.wishes = [], False          # registers an i2c partner writes next, and whether more may come
        for program, names, who in (("uart_rx", {"ui0": 1}, "uart"), ("spi_regs", {"uio0": 1, "uio1": 0, "uio3": 0}, "spi"),
                                    ("spi_look", {"uio0": 1, "uio1": 0, "uio3": 0}, "spi"), ("swd_target", {"uio2": 1}, "probe"),
                                    ("jtag_tap", {"uio0": 1, "uio1": 1, "uio3": 1}, "ctrl")):
            for name, v in names.items() if program in plan.swaps else ():
                b.drive(plan.wire(program, name), v, who)

    def seat(self, program):
        """our models call their wires 0 to 3, as programs do with uio0 to uio3"""
        return Seat(self.b, {i: self.plan.wire(program, f"uio{i}") for i in range(4)})

    def queues(self, program):
        return self.plan.queue(program, 0), self.plan.queue(program, 1)

    async def rest(self, r, most):
        await Timer(r.randrange(1, most), "us")

    async def lates(self):
        """a thread which ends leaves its mark only until its slot starts again"""
        while not self.over:
            self.late |= (await self.c.frame(8, read=3))[2]
            await Timer(150, "us")

    # ---- serial lines and ps/2 ----
    def prints(self):
        """what our uart sends, from now on"""
        bit = self.plan.wire("uart_tx", "uo0") - UO
        line = Line(lambda: self.c.uo(bit), self.c.dut.uo_out)
        cocotb.start_soon(line.run())

        def check(sent):
            got = uart.decode(line, 115200)
            assert [f["data"] for f in got] == sent and all(f["stop"] for f in got)
            assert max((f["error"] for f in got), default=0) < 0.02
            self.did("uart bytes sent", len(sent))
        return check

    async def says(self, r, data):
        await uart.send(lambda v: self.b.drive(self.plan.wire("uart_rx", "ui0"), v, "uart"), data, 115200 * r.uniform(0.98, 1.02))
        self.did("uart bytes heard", len(data))

    async def serial(self):
        """both ways at once, each with its own queue"""
        r, sent, check = rng("uart"), [], self.prints()
        while self.more():
            out, data = some(r, 4), some(r, 8)
            await uart.feed(self.c, self.plan.queue("uart_tx", 0), out)
            sent += out
            await self.says(r, data)
            assert await self.pulled(self.plan.queue("uart_rx", 1), 8) == data
            await self.rest(r, 100)
        await Timer(600, "us")
        check(sent)

    async def keys(self, typist=None):
        """a ps/2 host hears keys, which our host or a serial line types, and sends a byte back now and then"""
        r, h, (give, back) = rng("ps2"), ps2.Host(self.b), self.queues("ps2_device")
        while self.more():
            data = some(r, r.randrange(1, 4))
            if typist:
                cocotb.start_soon(typist(r, data))
            else:
                await self.c.push(give, data)
            assert [await h.receive() for _ in data] == data
            await Timer(60, "us")
            v = r.getrandbits(8)
            assert await h.send(v)
            assert await self.pulled(back, 1) == [v]
            self.did("ps/2 bytes", len(data) + 1)
            await self.rest(r, 100)

    # ---- spi and i2c ----
    async def ask(self, seat, half, out, n=0):
        """a frame in mode 0, which gives n bytes behind those it sends"""
        got = []
        seat.drive(0, 0, "spi")
        await Timer(half, "ps")
        for byte in out + [0] * n:
            v = 0
            for i in reversed(range(8)):
                seat.drive(1, byte >> i & 1, "spi")
                await Timer(half, "ps")
                v = v << 1 | seat.level[2]
                seat.drive(3, 1, "spi")
                await Timer(half, "ps")
                assert seat.level[2] == v & 1, "miso moved before sck fell"
                seat.drive(3, 0, "spi")
            got.append(v)
        await Timer(half, "ps")
        seat.drive(0, 1, "spi")
        await Timer(2 * half, "ps")
        self.did("spi bytes", len(got))
        return got[len(out):]

    async def spi_regs(self, regs, own):
        r, seat = rng("spi"), self.seat("spi_regs")
        half = round(1e6 * r.uniform(0.98, 1.05))           # 500 kHz
        while self.more():
            data = some(r, r.randrange(1, 4))
            at = r.choice(own[:len(own) - len(data) + 1])
            for i, v in enumerate(data):
                regs.begin(at + i, v)
            await self.ask(seat, half, [at] + data)
            for i in range(len(data)):
                regs.end(at + i)
            at, since = r.randrange(16), now()
            for i, v in enumerate(await self.ask(seat, half, [at | 0x80], 4)):
                regs.check((at + i) % 16, v, since)
            await self.rest(r, 60)

    async def spi_look(self, regs, firsts):
        """reads two words in a row"""
        r, seat = rng("spi"), self.seat("spi_look")
        half = round(1e6 * r.uniform(0.98, 1.05))
        while self.more():
            at, since = r.choice(firsts), now()
            a, b, c, d = await self.ask(seat, half, [at], 4)
            for i, v in enumerate((a << 8 | b, c << 8 | d)):
                regs.check(at + i, v, since)
            await self.rest(r, 60)

    async def i2c_regs(self, regs, own, firsts=range(16)):
        """writes some registers of its own, or what another partner wishes, and reads four in a row"""
        r = rng("i2c")
        ctrl = i2c.Controller(OpenBus(self.b, self.plan.wire("i2c_regs", "uio2"), self.plan.wire("i2c_regs", "uio3")), 400)
        while self.more() or self.wishes:
            data = some(r, r.randrange(1, 4))
            at = r.choice(own[:len(own) - len(data) + 1])
            wish = self.wish[:1]
            if wish:
                at, data = wish[0]
            for i, v in enumerate(data):
                regs.begin(at + i, v)
            await ctrl.start()
            for v in [0xA0, at] + data:
                assert await ctrl.write(v)
            await ctrl.stop()
            for i in range(len(data)):
                regs.end(at + i)
            del self.wish[:len(wish)]               # one which came meanwhile has to wait
            at, since = r.choice(firsts), now()
            await ctrl.start()
            assert await ctrl.write(0xA0) and await ctrl.write(at)
            await ctrl.start()
            assert await ctrl.write(0xA1)
            got = [await ctrl.read(i < 3) for i in range(4)]
            await ctrl.stop()
            for i, v in enumerate(got):
                regs.check((at + i) % 16, v, since)
            self.did("i2c bytes", len(data) + 9)
            await self.rest(r, 60)

    async def i2c_ctrl(self):
        """a memory whose edges keep all times of its standard at 100 kHz"""
        r, seat, (give, back) = rng("i2c"), self.seat("i2c_ctrl"), self.queues("i2c_ctrl")
        seat.clashes = self.b.clashes
        m, w = i2c_bus.Memory(seat, 0x50), i2c_bus.Watcher(seat, 100)
        cocotb.start_soon(m.run())
        cocotb.start_soon(w.run())
        while self.more():
            at, data = r.randrange(250), some(r, r.randrange(1, 5))
            await self.c.push(give, [0xA0 | START, at] + data[:-1] + [data[-1] | STOP])
            assert await self.pulled(back, len(data) + 2) == [0] * (len(data) + 2)
            await Timer(40, "us")               # a stop comes behind a last answer
            assert m.mem[at:at + len(data)] == data
            await self.c.push(give, [0xA0 | START, at, 0xA1 | START] + [READ] * (len(data) - 1) + [READ | NACK | STOP])
            assert await self.pulled(back, len(data) + 3) == [0, 0, 0] + data
            self.did("i2c bytes", 2 * len(data) + 5)
            await self.rest(r, 60)
        await Timer(20, "us")
        w.clean()

    # ---- debug ports ----
    async def jtag_host(self):
        """a chip with an id and a register of 32 bits"""
        r, tap, (give, back) = rng("jtag"), jtag.Tap(self.seat("jtag_host"), 4, 0x4BA00477), self.queues("jtag_host")
        cocotb.start_soon(tap.run())

        async def scan(n, v=0, ir=0):
            k = (n + 15) // 16
            await self.c.push(give, [n | ir] + [v >> 16 * i & 0xFFFF for i in range(k)])
            return sum(w << 16 * i for i, w in enumerate(await self.pulled(back, k)))
        await self.c.push(give, [RESET])
        assert await scan(32) == 0x4BA00477
        while self.more():
            old, v = tap.data, r.getrandbits(32)
            assert await scan(4, 8, IR) == 1
            assert await scan(32, v) == old and tap.data == v
            self.did("jtag scans", 2)
            await self.rest(r, 60)

    async def jtag_tap(self):
        r, j = rng("jtag"), jtag.Controller(self.seat("jtag_tap"), 0.5 * rng("tck").uniform(0.95, 1))
        await j.reset()
        assert await j.dr(0, 32) == 0x4BA09477
        old = 0
        while self.more():
            v = r.getrandbits(32)
            assert await j.ir(8, 4) == 1
            assert await j.dr(v, 32) == old
            old = v
            self.did("jtag scans", 2)
            await self.rest(r, 60)
        at = self.plan.own["jtag_tap"]["REG"]
        assert await self.c.read(at, 2) == [old & 0xFFFF, old >> 16]

    async def swd_target(self, regs):
        """a debugger writes registers of an access port, each kept in two words"""
        r, p = rng("swd"), swd.Probe(self.seat("swd_target"), 0.5 * rng("swclk").uniform(0.95, 1))
        await p.switch()
        assert await p.get(0, 0) == (1, 0x2BA01477)
        last = 0
        while self.more():
            i, v = r.randrange(4), r.getrandbits(32)
            for at, does in (4 * i + 1, p.put(1, i * 4, v)), (14, p.get(1, i * 4)):     # a read copies to word 14
                regs.begin(at, v & 0xFFFF)
                regs.begin(at + 16, v >> 16)
                assert await does in (1, (1, last))
                regs.end(at)
                regs.end(at + 16)
            last = v
            assert await p.get(0, 12) == (1, v)
            self.did("swd transfers", 3)
            await self.rest(r, 60)

    async def swd_host(self):
        r, t, (give, back) = rng("swd"), swd.Target(self.seat("swd_host")), self.queues("swd_host")
        cocotb.start_soon(t.run())

        async def get(ap, addr):
            await self.c.push(give, [ap | GET | addr])
            assert await self.pulled(back, 1) == [1]
            lo, hi = await self.pulled(back, 2)
            return hi << 16 | lo
        await self.c.push(give, [SWITCH])
        assert await self.pulled(back, 1) == [0]
        assert await get(0, 0) == 0x0BC11477
        while self.more():
            addr, v = 4 * r.randrange(4), r.getrandbits(32)
            await self.c.push(give, [AP | addr, v & 0xFFFF, v >> 16])
            assert await self.pulled(back, 1) == [1]
            assert t.ap[addr] == v
            await get(AP, addr)
            assert await get(0, 12) == v
            self.did("swd transfers", 3)
            await self.rest(r, 60)
        assert "bad request" not in t.log

    # ---- can, usb and ethernet ----
    async def can(self):
        """two nodes and our chip share a bus, and each has to hear all frames of both others"""
        c, rate, bus = self.c, MHZ * 1e6 / self.plan.own["can"]["BIT"], can.Bus()
        give, heard, result = (self.plan.queue("can", i) for i in range(3))
        cocotb.start_soon(can.attach_chip(bus, c, self.plan.wire("can", "ui0") - UI, self.plan.wire("can", "uo0") - UO))
        nodes = [can.Node(bus, rate, rng(f"can {i}").uniform(-0.004, 0.004), f"node {i}") for i in range(2)]
        got, ours, left = [[], []], [], [3]

        def frame(r, who):
            ext = r.random() < 0.4
            ident = r.getrandbits(29 if ext else 11) & ~3 | who         # so no two senders ever share an id
            if r.random() < 0.15:
                return can.Frame(ident, [], ext, remote=True, length=r.randrange(9))
            return can.Frame(ident, some(r, r.randrange(9)), ext)

        async def node(i):
            r, n = rng(f"frames {i}"), nodes[i]
            while self.more():
                n.send(frame(r, i))
                while n.queue:
                    await Timer(20, "us")
                await self.rest(r, 500)
            left[0] -= 1

        async def chip():
            r = rng("frames")
            while self.more():
                ours.append(frame(r, 2))
                await c.push(give, words(ours[-1]))
                assert await self.pulled(result, 1) == [0]
                await self.rest(r, 500)
            left[0] -= 1

        async def hear():
            while left[0] or sum(map(len, got)) < sum(len(n.sent) for n in nodes):
                head = (await c.pull(heard))[0]
                if head is None:
                    await Timer(20, "us")
                    continue
                ident = (await self.pulled(heard, 1))[0]
                if head & 32:
                    ident = ident << 16 | (await self.pulled(heard, 1))[0]
                remote, n = bool(head & 16), head & 15
                got[ident & 1].append(can.Frame(ident, await self.pulled(heard, 0 if remote else n), bool(head & 32), remote, n))

        for n in nodes:
            cocotb.start_soon(n.run())
        for task in [cocotb.start_soon(t) for t in (node(0), node(1), chip(), hear())]:
            await task
        await Timer(100, "us")
        assert [n.errors for n in nodes] == [[], []]
        assert got == [n.sent for n in nodes]
        for i, n in enumerate(nodes):
            assert [f for f in n.got if f.ident & 3 == 2] == ours
            assert [f for f in n.got if f.ident & 3 != 2] == nodes[1 - i].sent
        self.did("can frames heard", sum(map(len, got)))
        self.did("can frames sent", len(ours))

    async def usb(self):
        """a host gives our keyboard an address, then asks for reports and sets lights, which leave over a serial line"""
        c, r, lights, check, want = self.c, rng("usb"), [], self.prints(), DATA0
        h = usb.Host(c, low=True, error=r.uniform(-0.01, 0.01), pull=lambda: c.uo(0))
        h.skew = 200000
        cocotb.start_soon(h.run())
        await Timer(5, "us")
        assert h.name(h.state) == "J", "no pull up on d-"
        await h.reset(50)
        await Timer(20, "us")
        addr = r.randrange(1, 128)
        assert (await h.control(0, 0x80, 6, 0x0100, length=18))[:2] == [18, 1]
        assert await h.control(0, 0x00, 5, addr) == []
        assert (await h.control(addr, 0x80, 6, 0x0200, length=34))[:4] == [9, 2, 34, 0]
        assert await h.control(addr, 0x00, 9, 1) == []
        while self.more():
            await h.strobe()
            report = some(r, 8)
            await c.push(self.plan.queue("usb_kbd", 0), report)
            await self.rest(r, 100)
            got = NAK, None
            while got == (NAK, None):
                got = await h.fetch(addr, 1)
            assert got == (want, report)
            want ^= DATA0 ^ DATA1
            self.did("usb reports")
            if r.random() < 0.4:
                lights.append(r.getrandbits(8))
                assert await h.control(addr, 0x21, 9, 0x0200, out=lights[-1:]) == []
                self.did("usb light bytes")
            await self.rest(r, 200)
        await Timer(300, "us")
        check(lights)
        assert h.clash == 0

    async def eth(self, regs):
        """a station asks who is there and sends pings, each to an address which an i2c partner has just given to our chip"""
        r, me, ip = rng("eth"), [2, 0, 0, 0, 0, 1], [10, 0, 0, 2]
        you, your_ip = [0, 0x1B, 0x21] + some(r, 3), [10, 0, 0, 77]
        s = eth.Station(self.c, r.uniform(-1e-4, 1e-4), r.randrange(99))
        log, want = cocotb.start_soon(eth.watch(self.c, self.end - now() + 1_500_000_000)), []
        self.wishes = True
        while self.more():
            old, ip = ip, [10, 0, (ip[2] + r.randrange(1, 256)) % 256, r.randrange(3, 77)]
            self.wish.append((6, ip))
            while self.wish:
                await Timer(20, "us")
            data = some(r, r.randrange(89))
            for ask, answer in ((ping.arp(1, you, your_ip, [0] * 6, old, to=ping.BROADCAST), None),
                                (ping.arp(1, you, your_ip, [0] * 6, ip, to=ping.BROADCAST), ping.arp(2, me, ip, you, your_ip)),
                                (ping.echo(8, you, your_ip, me, ip, data), ping.echo(0, me, ip, you, your_ip, data))):
                if answer:
                    regs.begin(10, len(want) + 1)
                assert await s.send(eth.packet(ask)) == 0
                since = now()
                while answer and s.since is None:
                    await Timer(2, "us")
                    assert now() - since < 2_000_000_000, "no answer came"
                while s.since is not None:
                    await Timer(2, "us")
                await Timer(40 if answer else 150, "us")
                if answer:
                    regs.end(10)
                    want.append(eth.packet(answer))
                    self.did("ethernet answers")
                    self.did("ethernet bytes", 2 * len(want[-1]))
        self.wishes = False
        heard, _ = eth.hear(await log)
        assert [f[2] for f in heard] == want


async def play(dut, name, ms, crc, talks):
    """all programs of a plan and all partners at once, where talks gives tasks"""
    c = await fresh(dut)
    share(c)
    b, plan = Board(c), Plan(name)
    if "ping" in plan.swaps:
        c.set_ui(0, 0)
    if "usb_kbd" in plan.swaps:
        b.pull[plan.wire("usb_kbd", "uio0")] = 0    # a host pulls both wires down, and d- goes up again
    m = Mix(c, b, plan)
    cocotb.start_soon(b.run())
    await c.frame(10, addr=0, words=[v ^ ("poly" in PLANT) << 3 for v in crc])
    await c.write(0, [0] * 16)
    size = await start_all(c, *plan.parts)
    alive = (await c.status())["alive"]
    resting = plan.threads - ("ping" in plan.swaps)         # one more ends each frame
    assert bin(alive).count("1") == resting, f"{alive:b} run and not {resting}"
    start = now()
    m.end = start + ms * 1_000_000_000
    tasks = [cocotb.start_soon(t) for t in talks(m)]
    watch = cocotb.start_soon(m.lates())
    for task in tasks:
        await task
    m.over = True
    await watch
    s = await c.status()
    print(f"MIX {name} {size} instructions, {plan.threads} threads, {(now() - start) / 1e9:.2f} ms, " +
          ", ".join(f"{n} {k}" for k, n in sorted(m.count.items())))
    assert s["late"] | m.late == 0 and not b.clashes, (s, m.late, b.clashes[:3])
    assert s["alive"] == alive


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def with_can(dut):
    """a serial line types on ps/2, and i2c and spi partners share registers"""
    def talks(m):
        regs = Shared([0] * 16)
        return m.can(), m.keys(m.says), m.i2c_regs(regs, range(8)), m.spi_regs(regs, range(8, 16)), m.jtag_host()
    await play(dut, "with_can", 12, [0x8320, 0xEDB8, 0x4CD1, 0], talks)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def with_usb(dut):
    """light bytes leave over a serial line, and an spi partner reads what a debugger writes"""
    def talks(m):
        regs = Shared([0] * 2 + [0x1477] + [0] * 15 + [0x2BA0] + [0] * 13)
        return m.usb(), m.keys(), m.i2c_ctrl(), m.jtag_host(), m.swd_target(regs), m.spi_look(regs, range(1, 30, 4))
    await play(dut, "with_usb", 12, [0x14, 0, 0xA001, 0], talks)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def with_eth(dut):
    """an i2c partner gives our station an address, and an spi partner reads how many answers it gave"""
    def talks(m):
        regs = Shared([2, 0, 0, 0, 0, 1, 10, 0, 0, 2] + [0] * 6)            # word 11 changes with each frame
        return (m.eth(regs), m.serial(), m.keys(), m.i2c_regs(regs, range(12, 16), [*range(8), *range(12, 16)]),
                m.spi_look(regs, [*range(10), *range(12, 15)]), m.jtag_tap(), m.swd_host())
    await play(dut, "with_eth", 12, [0x8320, 0xEDB8, 0xA001, 0], talks)
