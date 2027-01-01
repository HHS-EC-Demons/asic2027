# SPDX-License-Identifier: Apache-2.0
"""tries each program from slow to fast beside outside parts, and a failure is a result as well"""

import collections
import csv
import functools
import os
import random

import cocotb
from cocotb.triggers import Timer

import flash
import i2c_bus
import jtag
import spi_kinds
import swd
import test_can
import test_eth
import test_flash
import test_i2c_targets
import test_jtag
import test_spi_kinds
import test_swd
import test_usb
import test_usb_fs
import uart
from board import now
from chip import CLK_PS, ROOT, asm, fresh, program
from line import Line
from slow_pads import Pads

CLK = 1e6 / CLK_PS          # MHz
FULL = os.environ.get("FULL") == "yes"  # each free slot takes its turn, see test/full.py
SLOW = [150, 120, 100, 75, 60, 50, 40, 34, 30, 26, 24, 22, 20, 18, 16, 14, 12, 10]  # clocks for a full chip
ALL = []
USED = []                   # files of programs a test loads
assemble = asm.assemble


def noted(text, name="input", defs=None):
    USED.extend(p for p in (name, f"programs/{name}.s", f"bench/{name}.s") if os.path.isfile(os.path.join(ROOT, p)) and p not in USED)
    return assemble(text, name, defs)


asm.assemble = noted


def measure(benchmark, counted, unit, settings, number=None, tries=3, pads=(0,), full=()):
    """settings go from slow to fast, a full chip begins with slower ones, number turns one into a rate, and a body may return a better one"""
    if FULL:
        settings, pads = [*full, *settings], (0,)

    def keep(body):
        for s in settings:
            for ns in pads:
                for seed in range(tries):
                    ALL.append((benchmark, counted, unit, s, number, ns, seed, body))
        return body
    return keep


def half(n):
    return CLK / (2 * n)


async def load(c, path, **defs):
    with open(os.path.join(ROOT, path)) as f:
        await c.load(asm.assemble(f.read(), path, defs))
    await c.go(0)


async def board(dut, ns):
    c = await fresh(dut)
    b = Pads(c, ns * 1000)
    cocotb.start_soon(b.run())
    return c, b


class Pace:
    """time between two rises of a clock wire, most common one and shortest one, as MHz"""

    def __init__(self, board, wire):
        self.b, self.wire, self.gaps = board, wire, collections.Counter()
        cocotb.start_soon(self.run())

    async def run(self):
        last = None
        while True:
            await self.b.rise(self.wire)
            if last is not None:
                self.gaps[round(now() - last, -2)] += 1
            last = now()

    def common(self):
        return 1e6 / self.gaps.most_common(1)[0][0]

    def top(self):
        return 1e6 / min(self.gaps)


# ---- uart

async def uart_send(dut, n, rnd, ns, name):
    c = await fresh(dut)
    with open(os.path.join(ROOT, name)) as f:
        await c.load(asm.assemble(f.read(), name, {"BIT": n}))
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    data = [rnd.getrandbits(8) for _ in range(15)]
    await c.push(0, data)
    await c.go(0)
    await c.cycles(15 * 10 * n + 200)
    for off in (-0.02, 0, 0.02):
        got = uart.decode(line, 1e12 / (n * CLK_PS) * (1 + off))
        assert [f["data"] for f in got] == data, "wrong bytes"
        assert all(f["stop"] for f in got), "a stop bit is low"
    assert all(b["at"] - a["at"] == 10 * n * CLK_PS for a, b in zip(got, got[1:])), "a gap between bytes"


measure("uart send", "15 bytes with no gap in any format", "Mbaud", [8, 7, 6, 5, 4, 3, 2, 1], lambda n: CLK / n, full=SLOW)(
    functools.partial(uart_send, name="programs/uart_any_tx.s"))
measure("uart send", "15 bytes with no gap in one format", "Mbaud", [4, 3, 2, 1], lambda n: CLK / n)(
    functools.partial(uart_send, name="bench/uart_fast.s"))


async def uart_receive(dut, n, rnd, ns, offs, name="programs/uart_any_rx.s"):
    c = await fresh(dut)
    await load(c, name, BIT=n)
    for off in offs:
        data = [rnd.getrandbits(8) for _ in range(14)]
        await Timer(rnd.randrange(1, CLK_PS), "ps")
        await uart.send_any(lambda v: c.set_ui(0, v), data, 1e12 / (n * CLK_PS) * (1 + off))
        await Timer(3 * n * CLK_PS + 500_000, "ps")
        got = [v for v in await c.pull(1, 16) if v is not None]
        assert got == data, "wrong bytes"


BITS = [16, 12, 10, 9, 8, 7, 6, 5]
OFF = "14 bytes with no gap from senders 3% off"
measure("uart receive", OFF + " in any format", "Mbaud", BITS, lambda n: CLK / n, full=SLOW[:-3])(
    functools.partial(uart_receive, offs=(0.03, -0.03)))
measure("uart receive", OFF + " in one format from tape", "Mbaud", [6, 5, 4, 3, 2], lambda n: CLK / n, tries=5)(
    functools.partial(uart_receive, offs=(0.03, -0.03), name="bench/uart_fast_rx.s"))


@measure("uart on one clock", "one chip talks to itself with no gap between 15 bytes", "Mbaud", [4, 3, 2, 1],
         lambda n: CLK / n, tries=5)
async def uart_self(dut, n, rnd, ns):
    c = await fresh(dut)
    with open(os.path.join(ROOT, "bench/uart_fast_rx.s")) as f:
        await c.load(asm.assemble(f.read(), "bench/uart_fast_rx.s", {"BIT": n}))
    with open(os.path.join(ROOT, "bench/uart_fast.s")) as f:
        prog = asm.assemble("halt\n" * 64 + f.read(), "bench/uart_fast.s", {"BIT": n})
    prog.code = prog.code[64:]
    await c.load(prog, 64)

    async def wire():
        while True:
            c.set_ui(0, c.uo(0))
            await dut.uo_out.value_change

    await c.go(64)              # its line has to rest high before a receiver starts
    cocotb.start_soon(wire())
    await c.go(0)
    data = [rnd.getrandbits(8) for _ in range(15)]
    await c.push(0, data)
    assert await c.drain(1, 15, 100) == data, "wrong bytes"


# ---- spi

CS, MOSI, MISO, SCK = 0, 1, 2, 3


async def spi_part(b, mode, reply, heard):
    """answers 7 ns after a clock edge as slow flash chips do, and data for it has to rest 5 ns before one"""
    pol, late = mode >> 1, mode & 1
    await b.fall(CS)
    for out in reply:
        v = 0
        for i in reversed(range(8)):
            if late:
                await b.to(SCK, 1 - pol)
            await Timer(7, "ns")
            b.drive(MISO, out >> i & 1, "part")
            await b.to(SCK, pol if late else 1 - pol)
            b.still(MOSI, 5)
            v = v << 1 | b.level[MOSI]
            if not late:
                await b.to(SCK, pol)
        heard.append(v)


async def spi_both(dut, n, rnd, ns, name):
    c, b = await board(dut, ns)
    mode = rnd.nth
    sent, reply, heard = [[rnd.getrandbits(8) for _ in range(12)] for _ in range(2)] + [[]]
    await load(c, name, HALF=n, PHASE=mode & 1, INV=mode & 2)
    pace = Pace(b, SCK)
    cocotb.start_soon(spi_part(b, mode, reply, heard))
    await c.push(0, sent[:-1] + [sent[-1] | 0x100])
    assert await c.drain(1, 12, 100 + 2 * n) == reply, "wrong bytes read"
    await b.until(CS, 1)
    assert heard == sent, "wrong bytes sent"
    return pace.common()


measure("spi controller", "bytes both ways in four modes", "MHz", [12, 10, 8, 7, 6, 5, 4, 3, 2], half,
        tries=4, pads=(0, 10), full=SLOW[:-1])(functools.partial(spi_both, name="programs/spi_ctrl.s"))
measure("spi controller", "bytes both ways in four modes by two threads", "MHz", [8, 6, 5, 4, 3, 2, 1], half,
        tries=4, pads=(0, 10))(functools.partial(spi_both, name="bench/spi_fast.s"))


@measure("spi controller", "words sent to a display", "MHz", [4, 3, 2, 1], half, tries=1)
async def spi_one_way(dut, n, rnd, ns):
    await test_spi_kinds.display.func(dut, n)


@measure("quad spi", "reads and writes a flash on four wires", "Mbit/s", [5, 4, 3, 2, 1],
         lambda n: 4 * CLK / (4 * n), tries=1)
async def quad(dut, n, rnd, ns):
    await test_spi_kinds.quad.func(dut, n)


@measure("quad spi", "reads and writes a flash on four wires, at most 48 words a burst", "Mbit/s", [5, 4, 3, 2, 1],
         lambda n: 4 * CLK / (2 * n), tries=2, pads=(0, 10))
async def quad_quick(dut, n, rnd, ns):
    c, b = await board(dut, ns)
    data = [rnd.getrandbits(8) for _ in range(256)]
    f = spi_kinds.QuadFlash(b, CS, SCK, [1, 2, 4, 5], data)
    cocotb.start_soon(f.run())
    await load(c, "bench/quad_fast.s", HALF=n)
    pace = Pace(b, SCK)
    words = test_spi_kinds.words
    await c.push(0, [0xEB, 2 | 8 << 8, 0x1234, 0x5600])
    assert await c.drain(1, 8) == words(data[0x56:0x66]), "wrong words read"
    await c.push(0, [0x16B, 2 | 1 << 8, 0x1234, 0x21])
    assert await c.drain(1, 1) == words(data[0x21:0x23]), "wrong words after an address on one line"
    new = [rnd.getrandbits(8) for _ in range(13)]
    await c.push(0, [0x06, 0, 0x38, 8] + words([0, 0, 0xF8] + new))
    data[0xF8:0xF8 + 8] = new[:8]
    data[0:5] = new[8:]
    await c.push(0, [0xEB, 2 | 47 << 8, 0, 0xF000])
    assert await c.drain(1, 47, 3000) == words((data + data)[0xF0:0xF0 + 94]), "wrong words read back"
    assert f.mem == data and f.writes == 1, "wrong bytes written"
    assert not b.clashes, "two parts drive one wire"
    return 4 * pace.common()


@measure("dual spi", "reads a flash on two wires", "Mbit/s", [5, 4, 3, 2, 1],
         lambda n: 2 * CLK / (2 * n), tries=1)
async def dual(dut, n, rnd, ns):
    await test_spi_kinds.dual.func(dut, n)


MHZ = [2, 3, 4, 5, 5.5, 6, 6.5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]


async def flash_target(dut, mhz, rnd, ns, name):
    c, b = await board(dut, ns)
    f = flash.Controller(b, mhz)
    f.gap = 2_000_000
    data = [rnd.getrandbits(8) for _ in range(256)]
    await c.write(256, data)
    await c.run("flash_guess")
    await c.cycles(200)
    assert await test_flash.good(f, data, name, rnd, 20), "wrong bytes"


for name, counted in [("9f", "answers read id of a flash"), ("03", "answers read of a flash"),
                      ("0b", "answers fast read of a flash")]:
    measure("spi target", counted, "MHz", MHZ, lambda mhz: mhz, pads=(0, 10))(
        functools.partial(flash_target, name=name))


# ---- i2c

async def i2c_controller(dut, n, rnd, ns, strict):
    c, b = await board(dut, ns)
    m = i2c_bus.Memory(b, 0x50)
    pace = Pace(b, i2c_bus.SCL)
    cocotb.start_soon(m.run())
    if strict:
        w = i2c_bus.Watcher(b, 1000)
        cocotb.start_soon(w.run())
    await c.run("i2c_multi", HIGH=n, DELAY=n)
    data = [rnd.getrandbits(8) for _ in range(6)]
    await c.push(0, [0x50, 7, 0x20] + data)
    assert await c.drain(1, 1, 300) == [0], "no answer"
    assert m.mem[0x20:0x26] == data, "wrong bytes sent"
    await c.push(0, [0x50, 1 | 6 << 8, 0x20])
    assert await c.drain(1, 7, 300) == [0] + data, "wrong bytes read"
    if strict:
        w.clean()
    return pace.common()


CLOCKS = [30, 25, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5]
measure("i2c by its standard", "keeps every time of a standard for 1 MHz", "MHz", CLOCKS, half, full=SLOW[:7])(
    functools.partial(i2c_controller, strict=True))
measure("i2c controller", "a memory answers and no byte is wrong", "MHz", CLOCKS, half, full=SLOW[:7])(
    functools.partial(i2c_controller, strict=False))


@measure("i2c target", "answers as a memory of 256 bytes", "MHz",
         [0.4, 0.6, 0.8, 1, 1.2, 1.4, 1.7, 2, 2.4, 2.8, 3.4], lambda mhz: mhz, tries=1, full=[0.1, 0.2, 0.3])
async def i2c_target(dut, mhz, rnd, ns):
    khz = round(mhz * 1000)
    if khz not in i2c_bus.LIMITS:
        i2c_bus.LIMITS[khz] = tuple(round(v * 1000 / khz) for v in i2c_bus.LIMITS[1000])
    await test_i2c_targets.eeprom.func(dut, khz)


# ---- buses with a rate of their own

@measure("can", "hears frames of senders 0.5% off", "Mbit/s", [120, 60, 48, 30],
         lambda n: CLK / n, tries=1, full=[480, 240])
async def can_hears(dut, n, rnd, ns):
    kbit = round(60000 / n)
    test_can.KBIT[kbit] = n
    # a bus this fast has to be short
    begin = test_can.begin
    test_can.begin = functools.partial(begin, delay=min(60, n))
    try:
        await test_can.hears.func(dut, kbit, rnd.choice([-0.005, 0.005]))
    finally:
        test_can.begin = begin


@measure("usb", "a keyboard at low speed answers its host", "Mbit/s", [1.5], lambda r: r, tries=1)
async def usb_low(dut, r, rnd, ns):
    await test_usb.keyboard_enumerates.func(dut, 0.015)


@measure("usb", "a keyboard at full speed answers its host", "Mbit/s", [12], lambda r: r, tries=1)
async def usb_full(dut, r, rnd, ns):
    await test_usb_fs.keyboard_enumerates.func(dut, 0.0025, 9000, 0)


@measure("ethernet", "sends frames of 14 to 256 bytes", "Mbit/s", [10], lambda r: r, tries=1)
async def eth_sends(dut, r, rnd, ns):
    await test_eth.sends.func(dut)


@measure("ethernet", "hears frames of 60 to 508 bytes with 7 ns of jitter", "Mbit/s", [10], lambda r: r, tries=1)
async def eth_hears(dut, r, rnd, ns):
    await test_eth.hears.func(dut, 1e-4, 7000)


# ---- debug ports

def with_pads(module, ns):
    module.Board = functools.partial(Pads, ps=ns * 1000)


@measure("jtag host", "scans of two devices", "MHz", [12, 10, 9, 8, 7, 6, 5, 4, 3], half, tries=1, pads=(0, 10), full=SLOW[:-1])
async def jtag_host(dut, n, rnd, ns):
    with_pads(test_jtag, ns)
    await test_jtag.jtag_host.func(dut, n)


@measure("jtag target", "scans of a chain", "MHz", [0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3, 3.5, 4],
         lambda mhz: mhz, tries=1, pads=(0, 10), full=[0.2, 0.3, 0.4, 0.5, 0.6])
async def jtag_target(dut, mhz, rnd, ns):
    with_pads(test_jtag, ns)
    await test_jtag.jtag_target.func(dut, mhz)


@measure("jtag target", "scans of a chain and a walk through all states", "MHz", [1, 1.5, 2, 2.5, 3, 3.5], lambda mhz: mhz,
         pads=(0, 10))
async def jtag_walk(dut, mhz, rnd, ns):
    c, b = await board(dut, ns)
    end = jtag.Tap(b, 5, 0x06433041, tdi=jtag.TDO, tdo=21, id_op=1)
    twin = jtag.Tap(b, 4, 0x4BA09477, tdo=22)
    j = jtag.Controller(b, mhz, tdo=21)
    await c.frame(10, addr=0, words=[8, 0, 0, 0x8000])
    await load(c, "bench/jtag_tap_fast.s")
    for t in (end, twin):
        cocotb.start_soon(t.run())
    await j.reset()
    assert await j.dr(0, 64) == 0x4BA09477 << 32 | 0x06433041, "wrong ids"
    v = rnd.getrandbits(32)
    await j.ir(8 << 5 | 31, 9)
    await j.dr(v << 1, 33)
    assert await c.read(0, 2) == [v & 0xFFFF, v >> 16], "wrong word"

    def same():
        shifts = twin.state in ("shdr", "shir")
        assert int(dut.uio_oe.value) >> jtag.TDO & 1 == shifts, f"tdo is {'off' if shifts else 'on'} in {twin.state}"
        assert b.level[jtag.TDO] == b.level[22], f"wrong tdo in {twin.state}"

    j.watch = same
    for _ in range(600):
        hold = twin.state in ("shdr", "shir")       # these last longer than others
        await j.clock(int(rnd.random() < (0.08 if hold else 0.4)), rnd.getrandbits(1))


@measure("swd host", "reads and writes of a port", "MHz",
         [(8, 14), (5, 14), (3, 14), (3, 13), (3, 12), (3, 11), (3, 10), (3, 8), (3, 6), (3, 4)],
         lambda s: CLK / sum(s), tries=1, pads=(0, 10), full=[(8, n) for n in (150, 100, 75, 60, 56, 52, 50, 48, 44, 40, 36, 30, 24, 18)])
async def swd_host(dut, s, rnd, ns):
    with_pads(test_swd, ns)
    await test_swd.swd_host.func(dut, s)


PACES = [(8, 8), (6, 6), (5, 5), (4, 4), (4, 3), (3, 3), (3, 2), (2, 2), (2, 1), (1, 1)]


@measure("swd host", "reads and writes of a port, each burst starts at once", "MHz", PACES,
         lambda s: CLK / sum(s), tries=3, pads=(0, 10))
async def swd_quick(dut, s, rnd, ns):
    c, b = await board(dut, ns)
    t = swd.Target(b)
    cocotb.start_soon(t.run())
    h = test_swd.Host(c)
    await load(c, "bench/swd_fast.s", LOW=s[0], HIGH=s[1], TRIES=20)
    pace = Pace(b, swd.CLK)
    await c.push(0, [0x200])
    assert await c.drain(1, 1) == [0], "no reset"
    assert await h.get(0, 0) == (1, 0x0BC11477), "wrong id"
    for _ in range(6):
        v = rnd.getrandbits(32)
        assert await h.put(1, 4, v) == 1, "no answer to a write"
        assert (await h.get(1, 4))[0] == 1, "no answer to a read"
        assert await h.get(0, 12) == (1, v), "wrong word"
    assert "bad request" not in t.log
    return pace.common()


@measure("jtag host", "scans of two devices, tdo read on a next fall", "MHz", PACES,
         lambda s: CLK / sum(s), tries=1, pads=(0, 10))
async def jtag_quick(dut, s, rnd, ns):
    with_pads(test_jtag, ns)
    c = await fresh(dut)
    b = test_jtag.Board(c)
    far = jtag.Tap(b, 4, 0x4BA00477, tdo=21)
    near = jtag.Tap(b, 5, 0x06433041, tdi=21, id_op=1, data_op=3, data_len=18)
    for t in (b, far, near):
        cocotb.start_soon(t.run())
    await load(c, "bench/jtag_fast.s", LOW=s[0], HIGH=s[1])
    pace = Pace(b, jtag.TCK)
    await c.push(0, [test_jtag.RESET])
    assert await test_jtag.scan(c, 64, 0) == 0x4BA00477 << 32 | 0x06433041, "wrong ids"
    for _ in range(6):
        v = rnd.getrandbits(18)
        await test_jtag.scan(c, 9, 15 << 5 | 3, test_jtag.IR)
        await test_jtag.scan(c, 19, v | 1 << 18)
        assert near.data == v, "wrong word sent"
        assert await test_jtag.scan(c, 19, 0) == v, "wrong word read"
    return pace.common()


@measure("swd target", "reads and writes by a probe", "MHz", [1, 2, 3, 4, 5, 6, 7, 8, 10, 12],
         lambda mhz: mhz, tries=1, pads=(0, 10), full=[0.2, 0.4, 0.6, 0.8])
async def swd_target(dut, mhz, rnd, ns):
    with_pads(test_swd, ns)
    await test_swd.swd_target.func(dut, mhz)


# ---- times

ARMED = """
        wire in=uio0 ck=uio0 out=uo0
        do 1 { now: d0 }
        do 8 stream { rise: d1 ; fall: d0 }
        pull x, 3               # stays here
"""
# reads another wire at an edge, then a branch picks an answer
CHOSEN = """
        wire in=uio1 ck=uio0 out=uo0
        do 1 { now: d0 }
loop:   do 1 { edge: get }
        bset io, 0, one
        do 1 { now: d0 }
        jmp loop
one:    do 1 { now: d1 }
        jmp loop
"""
BUSY = """
busy:   add x, 1
        jmp busy
"""


async def answer(dut, others, rnd, ns, text):
    c = await fresh(dut)
    c.set_uio(0, 0)
    c.set_uio(1, 0)
    prog = asm.assemble(text + BUSY, "answer")
    await c.load(prog)
    for _ in range(others):
        await c.go(prog.labels["busy"])
    await c.go(0)
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    took, v = [], 0
    for _ in range(150):
        await Timer(rnd.randrange(3_000_000, 5_000_000), "ps")
        v ^= 1
        c.set_uio(1, v)
        if text is CHOSEN:
            await Timer(1_000_000, "ps")
        c.set_uio(0, v)
        at = now()
        await Timer(2_900_000, "ps")
        moved = line.after(at, v)
        assert moved, "no answer"
        took.append((moved - at) / 1000)
    return min(took), max(took)


for others in (0, 13):
    beside = f" beside {others} busy threads" if others else ""
    measure("answer", "armed before an edge comes" + beside, "ns", [others])(
        functools.partial(answer, text=ARMED))
    measure("answer", "picked by a branch after an edge" + beside, "ns", [others])(
        functools.partial(answer, text=CHOSEN))


async def first_answer(dut, name, rnd, ns, send):
    c, b, f, _ = await test_flash.setup(dut, name, 2)
    line = Line(f.driven, dut.uio_oe)
    cocotb.start_soon(line.run())
    last, took = [], []

    async def watch(clocks):
        await b.fall(flash.CS)
        for _ in range(clocks):
            await b.rise(flash.SCK)
        last.append(now())

    for i in range(40):
        await Timer(CLK_PS + i * CLK_PS // 40 - now() % CLK_PS, "ps")
        cocotb.start_soon(watch(8 * len(send)))
        await f.frame([rnd.randrange(256) if v is None else v for v in send], 1)
        moved = line.after(last[-1], 1)
        assert moved, "no answer"
        took.append((moved - last[-1]) / 1000)
    return min(took), max(took)


for name, how in (("flash_guess", "four guesses"), ("flash_early", "one thread which branches on each bit"),
                  ("flash_plain", "one thread which waits for a whole command")):
    for what, send in (("read status", [0x05]), ("read id", [0x9F]), ("a read address", [3, 0, 0, None])):
        measure("first answer", f"from last bit of {what} to a flash reply by {how}", "ns", [name], tries=1)(
            functools.partial(first_answer, send=send))


AIMED = """
        wire in=uio0 ck=uio0 out=uo0
        mov p, 58               # a clock of 1 MHz has 60, and a level takes 2 to 3 of these to arrive and leave
        do 1 { now: d0 }
        do 8 stream { rise: ; p: dflip }
        pull x, 3               # stays here
"""


@measure("aimed answer", "a change aimed ahead at an edge of a 1 MHz clock, how far off", "ns", [0])
async def aimed(dut, s, rnd, ns):
    c = await fresh(dut)
    c.set_uio(0, 0)
    await c.load(asm.assemble(AIMED, "aimed"))
    await c.go(0)
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    await Timer(rnd.randrange(CLK_PS), "ps")
    edges = []
    for _ in range(150):
        c.set_uio(0, 1)
        edges.append(now())
        await Timer(500, "ns")
        c.set_uio(0, 0)
        await Timer(500, "ns")
    off = [min((t - e for t in line.times), key=abs) / 1000 for e in edges[2:-1]]
    return min(off), max(off)


@measure("output step", "least change of a pulse", "ns", [0], tries=1)
async def output_step(dut, s, rnd, ns):
    c = await fresh(dut)
    await c.load(asm.assemble("""
        wire out=uo0
        do 1 { now: d0 }
        mov x, 20
loop:   mov p, x
        do 1 { now: d1 ; p: d0 }
        mov p, 90
        do 1 { p: }
        add x, 1
        bne x, 30, loop
        halt
""", "step"))
    line = Line(lambda: c.uo(0), dut.uo_out)
    cocotb.start_soon(line.run())
    await c.go(0)
    await c.cycles(3000)
    low = line.levels.index(0)
    edges = line.times[line.levels.index(1, low):]
    wide = [b - a for a, b in zip(edges[::2], edges[1::2])]
    assert len(wide) == 10
    steps = {b - a for a, b in zip(wide, wide[1:])}
    assert len(steps) == 1, "steps differ"
    return steps.pop() / 1000


@measure("input step", "spread of measured times of an edge", "ns", [0], tries=1)
async def input_step(dut, s, rnd, ns):
    c = await fresh(dut)
    c.set_uio(0, 0)
    await c.load(asm.assemble("""
        wire in=uio0 ck=uio0
loop:   do 1 { rise: }
        push 1, t
        jmp loop
""", "stamp"))
    await c.go(0)
    off = []
    for i in range(400):
        await Timer(rnd.randrange(2_000_000, 2_100_000), "ps")
        c.set_uio(0, 1)
        at = now()
        await Timer(500, "ns")
        c.set_uio(0, 0)
        off.append(((await c.drain(1, 1))[0], at))
    first, begun = off[0]
    err = []
    for t, at in off:
        clocks, rest = divmod(at - begun, CLK_PS)
        d = (t - first - clocks + 0x8000) % 0x10000 - 0x8000
        err.append(d * CLK_PS - rest)
    return (max(err) - min(err)) / 1000


# ---- host port

async def talk(c, rnd, period, cmd, addr, words=(), read=0, pads=0):
    """one frame from a host whose clock has nothing to do with clk, with ps lost in pads on a way there and back"""
    rest = round(period / 2)
    await Timer(rnd.randrange(1, CLK_PS), "ps")
    c.set_ui(5, 0)
    await Timer(rest, "ps")

    async def bits(v, n):
        got = 0
        for i in reversed(range(n)):
            c.set_ui(6, v >> i & 1)
            await Timer(rest - pads, "ps")
            got = got << 1 | c.uo(7)        # a level which left this early gets there in time
            if pads:
                await Timer(pads, "ps")
            c.set_ui(7, 1)
            await Timer(rest, "ps")
            c.set_ui(7, 0)
        return got

    await bits(cmd << 4, 8)
    await bits(addr, 16)
    for w in words:
        await bits(w, 16)
    out = [await bits(0, 24) & 0xFFFF for _ in range(read)]
    await Timer(rest, "ps")
    c.set_ui(5, 1)
    await Timer(rest * 2, "ps")
    return out


@measure("host link", "random words written then read back", "Mbit/s", [7.5, 10, 11, 12, 13, 13.5, 14, 15, 16, 18, 20, 22], lambda mhz: mhz, pads=(0, 10, 20))
async def host_link(dut, mhz, rnd, ns):
    c = await fresh(dut)
    for _ in range(4):
        data = [rnd.getrandbits(16) for _ in range(24)]
        at = rnd.randrange(400)
        await talk(c, rnd, 1e6 / mhz, 2, at, data)
        got = await talk(c, rnd, 1e6 / mhz, 3, at, read=24, pads=1000 * ns)
        assert got == data, "wrong words"


@measure("reload", "20 reloads beside two waves and a uart, edges moved", "edges", [0], tries=1)
async def reload(dut, s, rnd, ns):
    c = await fresh(dut)
    prog = asm.assemble("""
        wire out=uo1
        mov p, 7
        do 8 stream now { p: dflip }
        pull x, 3               # stays here
other:  wire out=uo2
        mov p, 521
        do 8 stream now { p: dflip }
        pull x, 3
""", "waves")
    await c.load(prog)
    await c.go(0)
    await c.go(prog.labels["other"])
    keep = (await c.status())["alive"]
    lines = [Line(lambda k=k: c.uo(k), dut.uo_out) for k in (1, 2)]
    for one in lines:
        cocotb.start_soon(one.run())
    with open(os.path.join(ROOT, "programs", "uart_any_tx.s")) as f:
        source = f.read()
    took = []
    for i in range(20):
        at = 16 + rnd.randrange(400)
        text = "\n".join(["halt"] * at) + source
        new = asm.assemble(text, "uart", {"BIT": 20})
        new.code = new.code[at:]
        begun = now()
        await c.load(new, at)
        await c.frame(6, words=[at])
        took.append((now() - begun) / 1e6 / len(new.code))
        await c.push(0, [rnd.getrandbits(8) for _ in range(3)])
        await c.cycles(700)
        await c.stop(0xFFFF & ~keep)
    moved = 0
    for one, n in zip(lines, (7, 521)):
        edges = one.times[2:]
        assert len(edges) > 100
        moved += sum(b - a != n * CLK_PS for a, b in zip(edges, edges[1:]))
    dut._log.info(f"RELOAD {sum(took) / len(took):.2f} us an instruction with its start")
    return moved


@measure("reload time", "46 instructions come from a host at 15 Mbit/s and start", "us", [0], tries=1)
async def reload_time(dut, s, rnd, ns):
    c = await fresh(dut)
    c.half = 2
    prog = asm.assemble("""
        wire out=uo1
        do 1 { now: d0 ; now: d1 }
""" + "halt\n" * 45, "one")
    prog.code = prog.code[:46]
    line = Line(lambda: c.uo(1), dut.uo_out)
    cocotb.start_soon(line.run())
    begun = now()
    await c.load(prog)
    await c.go(0)
    return (line.after(begun, 1) - begun) / 1e6


# ---- one test for each setting

PART, PARTS = [int(v) for v in os.environ.get("BENCH_PART", "0/1").split("/")]
ONLY = [v for v in os.environ.get("BENCH_ONLY", "").split(",") if v]
MINE = [a for a in ALL if not ONLY or a[0] in ONLY][PART::PARTS]
OUT = os.environ.get("BENCH_OUT", "rates.csv")
with open(OUT, "w", newline="") as f:
    csv.writer(f).writerow("benchmark counted unit setting number most pads seed passed why program".split())


@cocotb.test(timeout_time=60, timeout_unit="ms")
@cocotb.parametrize(at=range(len(MINE)))
async def rate(dut, at):
    benchmark, counted, unit, setting, number, ns, seed, body = MINE[at]
    low = top = number(setting) if number else None
    passed, why = 0, "an outside part saw a broken rule"
    rnd = random.Random(f"{benchmark} {setting} {seed}")
    rnd.nth = seed
    USED.clear()
    try:
        got = await body(dut, setting, rnd, ns)
        if got is not None:
            low, top = got if isinstance(got, tuple) else (got, got)
        passed, why = 1, ""
    except Exception as e:
        why = (str(e) or type(e).__name__).split("\n")[0][:80]
        raise
    finally:
        with open(OUT, "a", newline="") as f:
            csv.writer(f).writerow([benchmark, counted, unit, setting, low, top, ns, seed, passed, why, " ".join(USED)])
