# SPDX-License-Identifier: Apache-2.0
"""outside sd card in sd mode, from part 1 of the sd physical layer specification

a card moves its wires within 14 ns after clk falls, and samples as clk rises, with levels still for 5 ns around
"""

import random

import cocotb
from cocotb.triggers import Timer

import sdcard
from board import Board, now
from chip import CLK_PS, fresh

DAT, CMD, CLK = range(4), 4, 5
BLOCK = 256
R1, R2, R3, NONE = 0x13, 0x09, 0x03, 0          # what follows a command, for our program
READ, WRITE, BUSY = 0x20, 0x40, 0x80
OK, SILENT, CHECK, EMPTY, DAMAGED, STUCK, TOLD = 0x8000, 0x8001, 0x8002, 0x8003, 0x8004, 0x8005, 0x8010
SPEED, WIDE = 0x8000, 0x4000
RCA = 0xB368
CID = 0x03_5344_5355303847_80_12345678_00E7
CSD = 0x400E00325B590000_3B377F800A40_40
APP = 100                       # added to numbers of a second set of commands


def bits(v, n):
    """high bit first"""
    return [v >> i & 1 for i in reversed(range(n))]


def value(bits):
    return int("".join(map(str, bits)), 2)


def crc7(v, n):
    return sdcard.crc(v.to_bytes(n, "big"), 0x09, 7)


def crc16(lane):
    return sdcard.crc(value(lane).to_bytes(len(lane) // 8, "big"), 0x1021, 16)


def register(v):
    """15 bytes with their check bits"""
    return v << 8 | crc7(v, 15) << 1 | 1


def lanes(data, wide):
    """bits of each wire in time order, where dat3 takes high bits of a nibble"""
    flat = [b for v in data for b in bits(v, 8)]
    return [flat[3 - n::4] for n in range(4)] if wide else [flat]


def words(data, wide):
    """how our program holds a block, 16 bits of a wire in a word with first one low"""
    each = [[value(k[i:i + 16][::-1]) for i in range(0, len(k), 16)] for k in lanes(data, wide)]
    return [w for group in zip(*each) for w in group]


def content(at):
    if at < 2:
        return [255 * at] * 512
    r = random.Random(at)
    return [r.getrandbits(8) for _ in range(512)]


class Card:
    """counts in blocks of 512 bytes, answers 4 clocks after a command, and sends a block after 20 more"""

    def __init__(self, board, tries=2):
        self.b, self.tries = board, tries
        self.state = 0              # as in its status, 3 with an address and 4 when picked
        self.wide = self.special = False
        self.errors = 0             # for a next status
        self.mem = {}
        self.cmd = []               # bits of a command so far
        self.say = []               # levels to come on cmd, one for each falling clk
        self.show = []              # and on dat0 to dat3
        self.block = None           # levels of dat0 to dat3 while a host writes
        self.at = self.rest = self.idle = 0
        self.least = 74             # clocks a host has to give before a next command
        self.fastest = 10**12
        self.spoil = None           # wire on which a block goes wrong
        self.lie = self.quiet = self.stuck = False
        cocotb.start_soon(self.run())

    async def run(self):
        b, last = self.b, -10**9
        while True:
            await b.rise(CLK)
            t = now()
            assert t - last >= 2_499_000 or self.state > 2, "over 400 khz before a card has an address"
            self.fastest = min(self.fastest, t - last)
            last = t
            wires = [CMD, *DAT[:4 if self.wide else 1]]
            for w in wires:
                b.still(w, 5)
            levels = [b.level[w] for w in wires]
            await Timer(5, "ns")
            assert levels == [b.level[w] for w in wires], "moved within 5 ns after clk"
            self.clock(levels[0], levels[1:])
            await b.fall(CLK)
            assert now() - t >= 10_000
            await Timer(14, "ns")
            b.drive(CMD, self.say.pop(0) if self.say else None, "card")
            for w, v in zip(DAT, self.show.pop(0) if self.show else [None] * 4):
                b.drive(w, v, "card")

    def clock(self, cmd, dat):
        if self.block is not None:
            self.take(dat)
        if self.say:
            return
        if not self.cmd and cmd:
            self.idle += 1
            return
        self.cmd.append(cmd)
        if len(self.cmd) == 48:
            v, self.cmd = value(self.cmd), []
            assert v >> 46 == 1 and v & 255 == crc7(v >> 8, 5) << 1 | 1, f"bad command {v:012x}"
            assert self.idle >= self.least, "too few clocks before a command"
            self.command(v >> 40 & 63, v >> 8 & 0xFFFFFFFF)
            self.idle, self.least = 0, 8 + bool(self.say)       # an end bit of an answer counts too

    def answer(self, n, arg, check=True):
        v = n << 32 | arg
        low = crc7(v, 5) << 1 | 1 if check else 0xFF
        self.say = [None] * 4 + bits(v << 8 | low ^ 4 * self.lie, 48)

    def command(self, n, arg):
        special, self.special = self.special, False
        status = self.errors | self.state << 9 | 0x100 | (0x20 if special or n == 55 else 0)
        self.errors = 0
        picked = arg >> 16 == RCA
        if n == 0:
            self.state, self.wide = 0, False
        elif n == 8 and self.state == 0:
            self.answer(8, arg & 0xFFF)
        elif n == 55 and (picked or self.state == 0):
            self.special = True
            self.answer(55, status)
        elif n == 41 and special and self.state == 0:
            self.tries -= 1
            assert arg >> 30 & 1, "host must accept large cards"
            self.state = self.tries <= 0
            self.answer(63, self.state << 31 | 0x40FF8000, check=False)
        elif n == 2 and self.state == 1:
            self.state = 2
            self.say = [None] * 5 + [0, 0] + [1] * 6 + bits(register(CID), 128)
        elif n == 3 and self.state in (2, 3):
            self.state = 3
            self.answer(3, RCA << 16 | status & 0x1FFF)
        elif n == 9 and self.state == 3 and picked:
            self.say = [None] * 5 + [0, 0] + [1] * 6 + bits(register(CSD), 128)
        elif n == 7 and self.state == 3 and picked:
            self.state = 4
            self.answer(7, status)
            self.show = [[None] * 4] * 2 + self.low(80)
        elif self.state != 4:
            self.errors |= 1 << 22
        elif n == 6 and special:
            self.wide = arg & 3 == 2
            self.answer(6, status)
        elif n == 13 and picked:
            self.answer(13, status)
        elif n == 17:
            self.answer(17, status)
            if not self.quiet:
                self.send(self.mem.get(arg, content(arg)))
        elif n == 24:
            self.answer(24, status)
            self.block, self.at, self.rest = [], arg, 0
        else:
            self.errors |= 1 << 22

    def low(self, n):
        """busy on dat0"""
        return [[0, None, None, None]] * (10**6 if self.stuck else n) + [[1, None, None, None]]

    def send(self, data):
        cols = [[0, *k, *bits(crc16(k), 16), 1] for k in lanes(data, self.wide)]
        if self.spoil is not None:
            cols[self.spoil][700] ^= 1
        cols += [[None] * len(cols[0])] * (4 - len(cols))
        self.show = [[None] * 4] * (len(self.say) + 20) + [list(row) for row in zip(*cols)]

    def take(self, dat):
        """a block from a host, then what this card thinks of it and a time of busy"""
        if not self.block and dat[0]:
            self.rest = 0 if self.say else self.rest + 1
            return
        assert self.rest >= 3, "block came less than 2 clocks after an answer"
        self.block.append(dat)
        if len(self.block) < 1 + 4096 // len(dat) + 17:
            return
        cols, self.block = [list(k) for k in zip(*self.block)], None
        good = all(k[0] == 0 and k[-1] == 1 and k[-17:-1] == bits(crc16(k[1:-17]), 16) for k in cols)
        good = good and self.spoil is None
        if good:
            flat = [b for row in zip(*(k[1:-17] for k in reversed(cols))) for b in row]
            self.mem[self.at] = [value(flat[i:i + 8]) for i in range(0, 4096, 8)]
        told = [0, *bits(2 if good else 5, 3), 1]
        self.show = [[None] * 4] * 2 + [[v, None, None, None] for v in told] + self.low(300 * good)


def session():
    """commands to wake a card and pick this one, with an argument, what follows, and 32 bits or a register back"""
    yield 0, 0, NONE, None
    yield 8, 0x1AA, R1, 0x1AA
    for ready in 0, 1:
        yield 55, 0, R1, 0x120
        yield APP + 41, 0x40FF8000, R3, ready << 31 | 0x40FF8000
    yield 2, 0, R2, register(CID)
    yield 3, 0, R1, RCA << 16 | 0x500


def pick(wide):
    yield 9, RCA << 16, R2, register(CSD)
    yield 7, RCA << 16, R1 | BUSY, 0x700
    if wide:
        yield 55, RCA << 16, R1, 0x920
        yield APP + 6, 2, R1, 0x920


def blocks(wide):
    """a few reads and writes"""
    for at in (0, 1, 0x20304) if wide else (0x20304,):
        yield 17, at, R1 | READ, 0x900
    for at in (7, 8) if wide else (7,):
        yield 24, at, R1 | WRITE | BUSY, 0x900
    yield 17, 7, R1 | READ, 0x900
    yield 13, RCA << 16, R1, 0x900


async def ask(c, n, arg, how):
    """gives an answer as a number, and a result"""
    raw = (0x40 | n % APP) << 32 | arg
    await c.push(0, [raw >> 24, raw >> 8 & 0xFFFF, (raw & 255) << 8 | how])
    got = await c.drain(1, 1)
    if got[0] >= 0x8000:
        return None, got[0]
    got += await c.drain(1, how & 15)
    v = sum(w << 16 * i for i, w in enumerate(reversed(got[:-1])))
    if how & 15 == 9:
        assert v & 255 == 255 and v >> 136 == 0x3F
        return v >> 8 & (1 << 128) - 1, got[-1]
    assert v >> 40 == (n % APP if how & 0x10 else 63)
    return v >> 8 & 0xFFFFFFFF, got[-1]


async def follow(c, steps):
    for n, arg, how, want in steps:
        assert await ask(c, n, arg, how) == (want, OK), (n, hex(arg))


async def bench(dut, half=3, wide=True, **defs):
    """a card which is ready to read and write"""
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    s = Card(b)
    await c.frame(0xA, addr=0, words=[0x8408, 0, 0x0048, 0])
    await c.run("sdmode_host", **defs)
    await follow(c, session())
    await c.push(0, [SPEED | half])
    await follow(c, pick(wide))
    await c.push(0, [SPEED | half | WIDE * wide])
    return c, b, s


@cocotb.test()
@cocotb.parametrize(half=[3, 6])
async def sdmode_host(dut, half):
    # 4 data wires at 10 mhz, or 1 at 5 mhz
    wide = half == 3
    c, b, s = await bench(dut, half, wide)
    for n, arg, how, want in blocks(wide):
        data = content(arg + 100)
        if how & WRITE:
            await c.write(BLOCK, words(data, wide))
        assert await ask(c, n, arg, how) == (want, OK), (n, hex(arg))
        if how & WRITE:
            assert s.mem[arg] == data
        if how & READ:
            assert await c.read(BLOCK, 256) == words(s.mem.get(arg, content(arg)), wide)
    assert abs(s.fastest - 2 * half * CLK_PS) < 50
    assert not b.clashes
    assert (await c.status())["late"] == 0


@cocotb.test()
async def sdmode_host_errors(dut):
    c, b, s = await bench(dut, TRIES=500, LONG=1)
    # a command this card does not know, which then shows in its status
    assert await ask(c, 60, 0, R1) == (None, SILENT)
    assert await ask(c, 13, RCA << 16, R1) == (0x400900, OK)
    s.lie = True
    assert (await ask(c, 13, RCA << 16, R1))[1] == CHECK
    s.lie = False
    for s.spoil in range(4):
        assert await ask(c, 17, 5, R1 | READ) == (0x900, DAMAGED)
    assert await ask(c, 24, 5, R1 | WRITE | BUSY) == (0x900, TOLD | 0b1011)
    s.spoil, s.quiet = None, True
    assert await ask(c, 17, 5, R1 | READ) == (0x900, EMPTY)
    s.quiet = False
    assert await ask(c, 17, 5, R1 | READ) == (0x900, OK)
    assert await c.read(BLOCK, 256) == words(content(5), True)
    s.stuck = True
    assert await ask(c, 24, 5, R1 | WRITE | BUSY) == (0x900, STUCK)
    assert not b.clashes


@cocotb.test()
async def sdmode_host_alone(dut):
    # no card
    c = await fresh(dut)
    b = Board(c)
    cocotb.start_soon(b.run())
    await c.run("sdmode_host")
    await c.push(0, [SPEED | 3])
    assert await ask(c, 8, 0x1AA, R1) == (None, SILENT)


NAMES = {
    0: ("GO_IDLE_STATE", "Reset all SD cards", None),
    2: ("ALL_SEND_CID", "Ask card for CID number", "R2"),
    3: ("SEND_RELATIVE_ADDR", "Ask card for new relative card address (RCA)", "R6"),
    7: ("SELECT/DESELECT_CARD", "Select / deselect card", "R6"),
    8: ("SEND_IF_COND", "Send interface condition to card", "R7"),
    9: ("SEND_CSD", "Send card-specific data (CSD)", "R2"),
    13: ("SEND_STATUS", "Send card status register", "R1"),
    17: ("READ_SINGLE_BLOCK", "CMD17", "R1"),
    24: ("WRITE_BLOCK", "CMD24", "R1"),
    55: ("APP_CMD", "Next command is an application-specific command", "R1"),
    APP + 6: ("SET_BUS_WIDTH", "Read SD config register (SCR)", "R1"),
    APP + 41: ("SD_SEND_OP_COND", "Send HCS info and activate the card init process", "R3"),
}


def heard():
    """what an outside decoder says about cmd for 4 data wires"""
    for n, arg, _, back in [*session(), *pick(True), *blocks(True)]:
        name, text, kind = NAMES[n]
        k = n % APP
        yield f"Argument: 0x{arg:08x}"
        yield f"CRC: 0x{crc7((0x40 | k) << 32 | arg, 5):x}"
        yield f"{'A' * (n > APP)}CMD{k} ({name}): {text}"
        if kind in ("R1", "R6", "R7"):
            yield f"Argument: 0x{back:08x}"
            yield f"CRC: 0x{crc7(k << 32 | back, 5):x}"
        if kind:
            yield f"Response: {kind}"
