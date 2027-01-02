# SPDX-License-Identifier: Apache-2.0
"""programs/keyboard.txt turns an old ps/2 keyboard into a usb keyboard, and no host takes part once all has started

A seed picks clocks, keys and faults on both cables. A second word in a seed plants a fault, so a test has to fail with "1 entry",
where one usage in a table is wrong, and with "1 rush", where our usb side gets less time than it needs. "1 log" prints each byte.
"""

import os
import random

import cocotb
from cocotb.triggers import Timer

import usb
from board import Board, now
from chip import GATES, ROOT, fresh
from keyboard import MIDDLE, MODS, NAMES, Keyboard, Reports
from pulse import join, start_all
from usb import DATA0, DATA1, NAK

SEED, *PLANT = (os.environ.get("FUZZ_SEED") or "1").split()
FULL = 171              # a word of usb_kbd, not 0 while a report waits
with open(os.path.join(ROOT, "programs", "keyboard.txt")) as f:
    PLAN = join.plan(f.read())
if "rush" in PLANT:
    PLAN = [(n, swaps, {**own, "TURN": 110} if n == "usb_kbd" else own) for n, swaps, own in PLAN]


class Desk:
    """an old keyboard, our chip and a usb host, and what each report has to say"""

    def __init__(self, dut, what, half, every):
        self.dut, self.r, self.half, self.every = dut, random.Random(f"{SEED} {what}"), half, every
        self.said, self.got, self.wish, self.waits = Reports(), [], [], []
        self.away = False           # a host which looks away asks for no report, and may miss some

    async def begin(self, plugged=True, plan=PLAN):
        r, c = self.r, await fresh(self.dut)
        self.c, self.b = c, Board(c)
        self.b.pull[0] = 0
        self.k = Keyboard(self.b, self.half, r)
        self.k.log, self.k.gone = "log" in PLANT, not plugged
        cocotb.start_soon(self.b.run())
        cocotb.start_soon(self.k.run())
        await c.frame(10, addr=0, words=[0x14, 0, 0xA001, 0])
        self.size = await start_all(c, *plan)
        if "entry" in PLANT:
            at = 432 + 0x1C // 2
            await c.write(at, [(await c.read(at))[0] ^ 1])
        self.alive = (await c.status())["alive"]
        self.start = now()
        h = self.h = usb.Host(c, low=True, error=r.uniform(-0.01, 0.01), pull=lambda: c.uo(0))
        h.skew = 200000
        cocotb.start_soon(h.run())
        await Timer(5, "us")
        await h.reset(50)
        await Timer(20, "us")
        self.addr = r.randrange(1, 128)
        assert await h.control(0, 0x00, 5, self.addr) == []
        assert await h.control(self.addr, 0x00, 9, 1) == []
        cocotb.start_soon(self.host())

    async def host(self):
        """asks for a report again and again, and sets lights"""
        want, missed = DATA0, False
        while True:
            await Timer(round(self.every * 1e6), "ps")
            if self.wish:
                self.k.note(f"a host sets lights {self.wish[0]}")
                assert await self.h.control(self.addr, 0x21, 9, 0x0200, out=[self.wish.pop(0)]) == []
            missed |= self.away
            p, got = (NAK, None) if self.away else await self.h.fetch(self.addr, 1)
            if p != NAK:
                n = len(self.got)
                self.k.note(f"a host gets report {n}, {got}")
                assert p == want and (missed or got == self.said.want[n]), f"report {n} is {got}, pid {p}, {self.said.want[n:n + 1]}"
                self.got.append(got)
                want ^= DATA0 ^ DATA1

    async def delays(self):
        """from a last falling edge of a keyboard's clock until a report waits for a usb host, in us"""
        full = self.dut.user_project.u_core.u_dmem.ram.i_SRAM_1P_behavioral_bm_bist.memory[FULL]
        while True:
            free = now()
            while not int(full.value):
                await Timer(200, "ns")
            if free < self.k.fell:      # or else this one had to wait for a report before it
                self.waits.append((now() - self.k.fell) / 1e6)
            while int(full.value):
                await Timer(200, "ns")

    async def room(self, n=2):
        """until a host has all but so many reports"""
        since = now()
        while len(self.got) < len(self.said.want) - n or len(self.k.codes) > 8:
            await Timer(20, "us")
            assert now() - since < 60e9, f"{len(self.got)} of {len(self.said.want)} reports came"

    def light(self, v=None):
        """a host sets new lights, which an old keyboard has in another order"""
        v = self.r.randrange(8) if v is None else v
        self.wish.append(v)
        self.lit = v << 1 & 6 | v >> 2

    async def heard(self):
        """until a keyboard shows these lights and has said all it had to say"""
        while self.wish or self.k.lights != self.lit or self.k.codes or self.k.answers or self.k.waits:
            await Timer(50, "us")

    async def press(self, key):
        self.said.press(key)
        self.k.press(key)
        await self.room()

    async def release(self, key):
        self.said.release(key)
        self.k.release(key)
        await self.room()

    async def done(self):
        """no report is missing and no other one comes"""
        await self.room(0)
        while self.k.codes or self.k.answers or self.k.waits:
            await Timer(20, "us")
        await Timer(round(3 * self.every + 300), "us")
        assert self.got == self.said.want
        s = await self.c.status()
        assert s["late"] == 0 and s["alive"] == self.alive and bin(self.alive).count("1") == 11, s
        assert self.h.clash == 0 and not self.b.clashes

    def tell(self, what):
        print(f"KEYBOARD {what}, {self.size} instructions, 11 threads, {(now() - self.start) / 1e9:.2f} ms, {len(self.got)} usb reports, " +
              f"{self.k.spoilt} bytes with wrong parity")
        if self.waits:
            print(f"KEYBOARD a report waits {min(self.waits):.1f} to {max(self.waits):.1f} us after a last bit, {len(self.waits)} reports")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def every_key(dut):
    """all 105 keys go down and up, on a keyboard ten times as fast as real ones"""
    d = Desk(dut, "keys", 3, 10)
    await d.begin()
    names = d.r.sample(NAMES, len(NAMES))
    for key in names:
        await d.press(key)
        if key != "pause":
            await d.release(key)
    await d.done()
    d.tell(f"{len(names)} keys")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def many_at_once(dut):
    """up to ten keys at once in any order, with repeats, broken bytes, new lights at any time, lost codes and restarts"""
    d = Desk(dut, "chords", 3, 10)
    await d.begin()
    r, k, held, lights = d.r, d.k, [], 0
    k.wrong = 0.05
    names = [n for n in NAMES if n not in MODS]
    for i in range(70):
        if i == 0 or r.random() < 0.1:
            k.refuse = r.randrange(3)
            d.light()
            lights += 1
            if r.random() < 0.5:
                await d.heard()
        if r.random() < 0.04:
            await d.room(0)
            r.choice((k.restart, k.overrun))()
            d.said.restart()
            held.clear()
        if len(held) == 10 or held and r.random() < 0.42:
            await d.release(held.pop(r.randrange(len(held))))
            continue
        key = r.choice([n for n in r.choice((MODS, MIDDLE + ["kp/", "print", "pause"], names, names)) if n not in held] or ["x"])
        if key in held:
            continue
        await d.press(key)
        if key != "pause":
            held.append(key)
            for _ in range(r.choice((0, 0, 0, 3))):
                k.repeat(key)
    while held:
        await d.release(held.pop())
    await d.heard()
    await d.done()
    d.tell(f"{lights} light bytes")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def host_looks_away(dut):
    """nobody asks for reports while eight keys go down and up, and afterwards no key hangs"""
    d = Desk(dut, "away", 3, 10)
    await d.begin()
    d.away = True
    keys = d.r.sample([n for n in NAMES if n not in MODS + ["pause"]], 8)
    for doing in [d.said, d.k]:
        for key in keys:
            doing.press(key)
        for key in keys[:-1]:
            doing.release(key)
    while d.k.codes:
        await Timer(20, "us")
    d.away = False
    await Timer(3, "ms")
    want = d.said.want
    assert d.got == want[:4] + want[-1:], "four reports wait, and then a last one tells how all keys are now"
    d.tell("a host looked away")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def plug_comes_and_goes(dut):
    """lights change while no keyboard is there, and later somebody pulls its plug half way through a byte with keys held down"""
    d = Desk(dut, "plug", 3, 10)
    await d.begin(False, [(n, swaps, {**own, "LIMIT": 6000} if n == "ps2_host" else own) for n, swaps, own in PLAN])
    for v in d.r.sample(range(1, 8), 3):
        d.light(v)
        await Timer(d.r.randrange(200, 1500), "us")
    for _ in range(3):
        d.k.restart()
        await d.heard()
        keys = d.r.sample([n for n in NAMES if n != "pause"], 4)
        for key in keys[:3]:
            await d.press(key)
        await d.room(0)
        d.k.press(keys[3])
        await Timer(d.r.randrange(8, 60), "us")
        d.k.gone = True
        d.said.restart()
        await d.room(0)
    d.k.restart()
    await d.heard()
    await d.press("a")
    await d.release("a")
    await d.done()
    d.tell("a plug out 3 times")


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def at_real_rate(dut):
    """a keyboard starts, hears about its lights, types and starts again with a key held down"""
    r = random.Random(f"{SEED} rate")
    d = Desk(dut, "real", r.uniform(30, 50), 1000)
    await d.begin()
    if not GATES:
        cocotb.start_soon(d.delays())
    k = d.k
    k.restart()
    d.light(2)
    await d.heard()
    await d.press("shift")
    await d.press(r.choice("abcdefghijklmnopqrstuvwxyz"))
    k.repeat(list(k.up)[-1])
    k.wrong = 1
    while not k.spoilt:
        await Timer(20, "us")
    k.wrong = 0
    await d.release("shift")
    await d.press("left")
    await d.room(0)
    k.restart()
    d.said.restart()
    await d.heard()
    await d.press("enter")
    await d.release("enter")
    await d.done()
    assert k.heard.count(0xFE) >= 1
    d.tell(f"clock at {500 / d.half:.1f} kHz")
