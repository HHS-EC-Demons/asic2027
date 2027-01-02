# SPDX-License-Identifier: Apache-2.0
"""physical checks of our chip on a board, each with a rule fixed before any run"""

import fcntl
import glob
import json
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))


def asset(name):
    """a file of this repo, or of our one file build"""
    if os.path.isfile(HERE):
        with zipfile.ZipFile(HERE) as z:
            if name not in z.namelist():
                raise Skip(f"{name} is not in this file")
            return lottery.turned(z.read(name)) if name == "lottery.csv" else z.read(name)
    for base in (HERE, os.path.join(HERE, ".."), os.path.join(HERE, "build")):
        if os.path.exists(os.path.join(base, name)):
            with open(os.path.join(base, name), "rb") as f:
                return f.read()
    raise FileNotFoundError(f"{name} is missing, take a whole copy of this repo")


if not os.path.isfile(HERE):
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    sys.path.append(os.path.join(HERE, "..", "signals"))
import asm  # noqa: E402
import ears  # noqa: E402
import line  # noqa: E402
import look  # noqa: E402
import lottery  # noqa: E402
import pair  # noqa: E402
import tight  # noqa: E402

# programs this script loads, each with its constants that hold a time, given for 60 mhz
PROGRAMS = {
    "uart_tx": [], "uart_rx": [], "uart_any_tx": [], "uart_any_rx": [], "uart_guess": [],
    "spi_ctrl": [], "spi_regs": [], "i2c_regs": ["STILL"], "i2c_eeprom": ["STILL"], "mdio_ctrl": [],
    "flash_guess": [], "flash_plain": [], "identify": [], "nine": [], "probe": [], "number": [],
    "jtag_tap": [], "swd_mem": [],
    "ds18b20": ["SAMPLE", "ANSWER", "LONG", "STILL"],
    "dht22_sensor": ["START", "WAIT", "ANSWER", "LOW", "ZERO", "ONE", "STILL"],
    "ir_part": ["GONE"], "nec_tx": ["UNIT", "ON", "OFF"], "nec_rx": ["LONG", "MID", "LIMIT", "PAST"],
    "rc5_tx": ["HALF", "ON", "OFF"], "rc5_rx": ["STEP", "LIMIT", "LOOK"], "rc6_tx": ["T", "ON", "OFF"],
    "rc6_rx": ["T", "LONG", "LIMIT", "SOON"], "sirc_tx": ["T", "ON", "OFF"], "sirc_rx": ["MID", "LIMIT", "SOON"],
    "ws2812_rx": ["SAMPLE", "LATCH"], "encoder": [],
    "usb_kbd": ["BIT"], "ps2_host": ["HOLD", "STILL"],
}
BAUDS = [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600]
RATES = {"uart_guess": 0, "identify": 36, "number": 36}     # data word of a table of bit rates
NINE = [None, "uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]        # names of nine.s
NINE_RATES = [*range(11), 16, 17, 18, 19]       # places of uart rates in its table of clocks per bit
USUAL = [600, 1200, 2400, 4800, 9600, 19200, 31250, 38400, 50000, 57600, 83333, 100000, 115200, 125000, 230400, 250000,
         460800, 500000, 921600, 1000000]

# bridge pins every board has
SERIAL_IN, SERIAL_OUT = 60, 61
FLASH = {"cs": 32, "mosi": 33, "sck": 34, "miso": 35, "wp": 36, "hold": 37}
PHY = {"mdc": 38, "mdio": 39, "reset": 40}
PS2 = {"clock": 38, "data": 39}
USB = {"plus": 24, "minus": 25, "pull": 26}         # a cable, and a 1.5 k resistor to its white wire
LAMPS = 56

CHICAGO = dict(zip(range(24), [8, 10, 9, 11, 19, 21, 20, 18, 7, 10, 9, 11, 26, 13, 3, 2,
                               16, 14, 15, 17, 4, 12, 5, 6]))
ADELAIDE = {0: 3, 1: 4}


def sockets(*names):
    return [f"{j}{n}" for j in names for n in (1, 2, 3, 4, 7, 8, 9, 10)]


# number of a board in its bitstream, serial rate, names of pins, last byte of flash ids, wires to a raspberry pi
BOARDS = {
    1: {"name": "arty", "baud": 3000000, "pins": sockets("JA", "JB", "JC", "JD"), "flash": [0x18], "phy": True,
        "ps2": False, "pi": CHICAGO},
    2: {"name": "basys3", "baud": 3000000, "pins": sockets("JA", "JB", "JC", "JXADC"), "flash": [0x15, 0x16],
        "phy": False, "ps2": True, "pi": {}},
    3: {"name": "acorn", "baud": 1000000, "pins": ["J5", "H5"], "flash": [0x19], "phy": False, "ps2": False,
        "pi": ADELAIDE},
}
BOARDS[4] = {**BOARDS[3], "name": "pair"}      # an acorn too, with two of our chips
MAKERS = {0x01: "spansion", 0x20: "micron", 0xC2: "macronix", 0xEF: "winbond", 0x9D: "issi"}

# 16 rows of 16 dots, leftmost dot is a high bit, as in test/test_number.py
DIGITS = """
0000 07E0 0FF0 1818 300C 300C 200C 6004 6004 2004 300C 300C 1818 1C38 0FF0 03C0
0000 00C0 01C0 07C0 0EC0 08C0 00C0 00C0 0080 0180 0180 0180 0180 0180 0180 0180
07C0 1FE0 1830 3010 3018 0010 0030 0070 00E0 01C0 0380 0700 0E00 1FFE 3FFC 0000
0700 1FE0 7870 2030 0030 0070 07E0 07C0 03F0 0030 0018 0018 4038 78F0 3FE0 0600
0040 00C0 0180 0300 0718 0E18 1C30 3830 3FFE 3FFC 00C0 00C0 0180 0180 0100 0000
0000 07FC 0FF8 0C00 0C00 1800 1FE0 1FF0 0018 0018 0008 0018 0038 7870 3FE0 0700
0018 0078 01E0 0380 0700 0E00 0C00 19E0 1FF8 3E1C 1C0C 180C 1C0C 0FF8 07F0 0000
0000 0FF8 FFF8 0030 0030 0060 0060 00C0 00C0 0080 0180 0180 0100 0300 0300 0300
0180 0FE0 1C78 1818 1818 1E38 0FF0 03E0 0F70 1C18 300C 300C 300C 1E38 0FF0 0000
0000 07E0 1FF0 3838 3018 6038 70F8 3FF0 1F30 0060 0060 00C0 01C0 0180 0300 0200
0000 4036 D036 786C 6C6C 36D8 3BD8 19B0 0DF0 0F60 0770 0658 07CC 07C0 0180 0180
07E0 0FF0 381C 300C 6666 6666 4662 C003 4C32 6C36 6FF6 77EE 381C 1FF8 07E0 0000
0180 0180 03C0 03C0 03C0 0660 0660 0C30 0C30 0FF0 1818 1818 300C 300C 2004 0000
0810 1838 387C 78C6 7986 180C 180C 181C 1038 1030 3060 30C0 31C0 3380 33FE 21FC
"""
DRAWINGS = [bytes.fromhex(row) for row in DIGITS.strip().splitlines()]
DRAWN = [*"0123456789", "scribble", "smile", "letter", "two digits"]


class Fail(Exception):
    """a rule was broken"""


class Skip(Exception):
    """a check has no part to work with on this board"""


CHECKS = []


def check(name, rule, pi=False, real=False, limit=60):
    """a check which ends as a failed one after limit seconds on a real board"""
    def keep(f):
        CHECKS.append((name, rule, pi, real, limit, f))
        return f
    return keep


def need(ok, text):
    if not ok:
        raise Fail(text)


class Score:
    """right answers of each kind, such as 15 of 16, so a check goes on after a miss"""

    def __init__(self):
        self.right = {}

    def add(self, kind, ok):
        good, n = self.right.get(kind, (0, 0))
        self.right[kind] = good + bool(ok), n + 1

    def end(self, text=None):
        """fails if there was a miss"""
        said = ", ".join(f"{k} {good} of {n}" for k, (good, n) in self.right.items())
        need(all(good == n for good, n in self.right.values()), said)
        return text or said


class Run:
    """one board under test, with a Raspberry Pi beside it or none"""

    def __init__(self, bench, pi, usb, rnd, log):
        self.b, self.pi, self.usb, self.rnd, self.log = bench, pi, usb, rnd, log
        self.port = bench.port
        self.real = self.port.gap > 0.01
        self.board = BOARDS[bench.board]
        self.held = {}          # program words our chip holds
        self.links = {}         # fpga pin to pins of a pi
        self.pairs = []         # two fpga pins on one wire
        self.minutes = 8        # for pair, learn, tight and each lottery
        self.numbers = ""       # of protocols for pair, learn or tight, all if empty
        self.draw = ""          # randomness of a later round, for a draw no simulation has played
        self.alone = lambda: None       # raises line.Lost once somebody else works here

    def few(self, real, model):
        """a smaller number in simulation, which runs thousands of times slower"""
        return real if self.real else model

    def bytes(self, n):
        return bytes(self.rnd.randrange(256) for _ in range(n))

    def bit(self, baud):
        return round(self.b.khz * 1000 / baud)

    # ---- programs
    def build(self, name, at=0, swap=(), **defs):
        """a program for our clock, placed behind at other instructions"""
        text = asset(f"programs/{name}.s").decode()
        for old, new in swap:
            need(old in text, f"{name} has no {old}, this script is older than its programs")
            text = text.replace(old, new)
        for const in PROGRAMS[name]:
            defs[const] = round(int(re.search(rf"\.equ {const} (\d+)", text)[1]) * self.b.khz / 60000)
        prog = asm.assemble("halt\n" * at + text, name, defs)
        prog.code = prog.code[at:]
        if name in RATES:
            for i, baud in enumerate(BAUDS):
                prog.data[RATES[name] + i] = self.bit(baud)
        prog.at = at
        return prog

    def load(self, prog):
        """program and data words, a simulated chip gets a program again only if another one was there"""
        if self.real or [self.held.get(prog.at + i) for i in range(len(prog.code))] != prog.code:
            self.held.update(enumerate(prog.code, prog.at))
            halves = [h for w in prog.code for h in (w & 0xFFFF, w >> 16)]
            self.b.send([0x10, prog.at * 2 >> 8, prog.at * 2 & 255], halves)
        at = sorted(prog.data)
        while at:
            n = 1
            while n < len(at) and at[n] == at[0] + n:
                n += 1
            self.b.write(at[0], [prog.data[a] for a in at[:n]])
            at = at[n:]
        return prog.at

    def fresh(self):
        """no wire driven by our chip, no thread runs, and our recorder begins again"""
        self.b.free()
        self.b.reset()
        self.b.record()

    def begin(self, *progs):
        starts = [self.load(p) for p in progs]
        for at in starts:
            self.b.start(at)

    def miss(self, got):
        """all we can know about a wrong answer goes into our raw log"""
        b = self.b
        self.log("miss, words", got, "and", b.drain(1, 64), "status", {k: hex(v or 0) for k, v in b.status().items()})
        self.log("miss, data words from 112", b.read(112, 16))
        self.log("miss, tape", *[f"{w or 0:04x}" for w in b.read(0x200, self.few(512, 32))])
        self.log("miss, clocks and levels", trace(b.recorded(self.few(4096, 64))))

    def pulses(self, *wires):
        """pulses of at most 50 ns on wires uio of our chip among all changes since record(), as a slow wire gives"""
        rec, most, out = self.b.recorded(self.few(4096, 256)), self.b.khz // 20000, []
        for w in wires:
            at = [t for (t, v), (_, was) in zip(rec[1:], rec) if (v ^ was) >> w & 1]
            out.append(sum(b - a <= most for a, b in zip(at, at[1:])))
        self.log("pulses of at most 50 ns", *[f"{n} on uio{w}" for w, n in zip(wires, out)], "among", len(rec), "changes")
        return sum(out)

    def lamps(self, n):
        """a number in binary on four lamps, long enough for a camera above a public board, then all are dark"""
        self.log("lamps", n)
        for bits, seconds in ((n, 0.7), (0, 0.15)):
            if self.board["name"] in ("acorn", "pair"):     # its lamps light at a low level, and its last one is right on a camera there
                bits = sum((~bits >> 3 - i & 1) << i for i in range(4))
            for i in range(4):
                self.b.say(bytes([ord("W"), LAMPS + i, line.SHOW["high" if bits >> i & 1 else "low"]]))
            if self.real:
                self.port.sleep(seconds)
            else:
                need(self.port.lamps() == bits, f"lamps show {self.port.lamps()} in place of {bits}")

    # ---- other sides
    def silence(self):
        """seconds until an unknown sender begins, at times longer than all rounds of a program take"""
        return self.rnd.uniform(0, 0.05) if self.real else self.rnd.choice([0, 0, self.rnd.uniform(0.005, 0.016)])

    def talk(self, data, baud, back=0, after=0, **form):
        """serial chip of this board sends data to our chip after so many seconds, and gets back bytes from it"""
        port = self.port

        def go():
            port.sleep(port.gap + after)
            port.set(baud, **form)
            port.write(data)
            got = port.read(back, max(4 * port.gap, 40 / baud)) if back else b""
            if not back:
                port.sleep(size * len(data) / baud)     # a usb chip may still hold bytes its driver calls sent
            port.set(self.b.baud)
            return got

        size = 10 + (form.get("parity", "N") != "N") + form.get("stop", 1) - 1
        return self.b.lend(after + 4 * port.gap + 1.05 * size * (len(data) + (20 if back else 0)) / baud + (
            4 * port.gap + 40 / baud if back else 0), go)

    def spi(self, frame):
        """one frame of spi_ctrl, gives bytes read"""
        out, n = [], len(frame)
        for i in range(0, n, 16):
            part = frame[i:i + 16]
            self.b.push(0, [v | (i + k == n - 1) << 8 for k, v in enumerate(part)])
            out += self.b.drain(1, len(part))
        need(len(out) == n, f"spi_ctrl gave {len(out)} of {n} bytes back")
        return bytes(out)

    def of_pi(self, g):
        """fpga pin on wire g of a Raspberry Pi"""
        for pin, gs in self.links.items():
            if g in gs:
                return pin
        raise Skip(f"no wire from GPIO{g} was found")

    def wired(self, *gs):
        """true if all these pins of a Raspberry Pi reach our fpga"""
        return bool(self.pi) and all(any(g in found for found in self.links.values()) for g in gs)

    def label(self, pin):
        return self.board["pins"][pin]

    def four(self):
        """pins which no cable of ours uses, an acorn has two real ones and two inside its fpga"""
        if self.pi:
            self.pi.free()
        return (0, 1, 30, 31) if len(self.board["pins"]) < 32 else (28, 29, 30, 31)


def others(a):
    return [b for b in range(4) if b != a]


def verdict(rnd, guess):
    """what a round and a guess of identify.s stand for"""
    if rnd == 0:
        scl = guess // 3
        return "i2c", scl, others(scl)[guess % 3]
    if rnd < 5:
        cs, i = guess // 3, guess % 3
        return "spi", cs, others(cs)[(i + 1) % 3], others(cs)[(i + (0 if rnd < 3 else 2)) % 3], rnd % 2
    return "uart", guess & 3, BAUDS[min(7, (rnd - 5) % 3 * 3 + (guess >> 2))], rnd >= 8


def told(r, n):
    """verdict of identify.s, or None, and n words behind it"""
    got = r.b.drain(1, 2 + n, wait=r.port.long)
    return (verdict(*got[:2]), got[2:]) if len(got) > 1 else (None, got)


# ---------------------------------------------------------------- our chip alone

@check("who", "bridge and chip answer 0x2027, with 14 slots and commit of this build")
def who(r):
    b = r.b
    version = b.status()["version"]
    r.log("clock khz", b.khz, "slots", b.slots, "commit", b.commit, "chip", hex(version or 0))
    need(version == 0x2027 and b.slots == 14, f"chip says {version}, {b.slots} slots")
    need(r.commit in (None, b.commit), f"board holds {b.commit}, this script belongs to {r.commit}")
    return f"14 slots at {b.khz / 1000:g} MHz, commit {b.commit}"


@check("clock", "1 s on our chip's clock takes 0.99 to 1.01 s here")
def clock(r):
    took = []
    for part in (0.2, 1.2):
        t = r.port.now()
        r.b.lend(part * r.port.span)
        took.append(r.port.now() - t)
    ratio = (took[1] - took[0]) / r.port.span
    r.log("lends took", took)
    need(0.99 < ratio < 1.01, f"{ratio:.4f} s")
    return f"{ratio:.4f} s"


@check("memory", "512 data, 512 tape and 511 program words hold two sets of random words with no bit wrong")
def memory(r):
    b, wrong = r.b, 0
    r.fresh()
    for turn in range(r.few(2, 1)):
        for name, at in (("data", 0), ("tape", 0x200)):
            words = [r.rnd.randrange(65536) for _ in range(512)]
            b.write(at, words)
            got = b.read(at, 512)
            bad = [i for i in range(512) if got[i] != words[i]]
            r.log("memory", name, "turn", turn, "wrong words", bad)
            wrong += len(bad)
    for shift in (0, 1):        # each word holds a random number in one turn and sends it in another
        words = [r.rnd.randrange(65536) for _ in range(255)]
        text = "        push 1, zero\n" * shift
        for w in words:
            reg = r.rnd.choice("xyzpq")
            text += f"        mov {reg}, {w}\n        push 1, {reg}\n"
        prog = asm.assemble(text + "        halt\n", "words")
        prog.at = 0
        r.fresh()
        r.begin(prog)
        got = b.drain(1, 255 + shift)[shift:]
        bad = [i for i in range(255) if i >= len(got) or got[i] != words[i]]
        r.log("memory program turn", shift, "wrong words", bad)
        wrong += len(bad)
    need(not wrong, f"{wrong} words wrong")
    return "0 words wrong"


# ---------------------------------------------------------------- wires

@check("host", "our host port takes and gives 1,024 random words at each of 4 rates, up to a fourth of our clock, with no bit wrong")
def host(r):
    b, wrong, rates = r.b, 0, (6, 4, 3, 2)
    r.fresh()
    try:
        b.pace(6)
    except line.Lost:
        raise Skip("this bitstream is older than our faster host port") from None
    try:
        for half in rates:
            b.pace(half)
            for at in 0, 0x200:
                words = [r.rnd.randrange(65536) for _ in range(r.few(512, 64))]
                b.write(at, words)
                got = b.read(at, len(words))
                bad = [i for i, w in enumerate(words) if got[i] != w]
                r.log("host", half, "clocks for half a period, from", at, "wrong words", bad)
                wrong += len(bad)
    finally:
        b.pace(6)
    need(not wrong, f"{wrong} words wrong")
    return f"0 words wrong at {', '.join(f'{b.khz / 2000 / half:g}' for half in rates)} MHz"


@check("wires", "every known wire to a Raspberry Pi follows both of its ends, on a bare board one jumper is found")
def wires(r):
    b, pi, n = r.b, r.pi, len(r.board["pins"])
    r.fresh()
    if pi:
        pi.free()
    idle, idle_pi = b.levels(), pi.get() if pi else 0
    stuck = [r.label(p) for p in range(n) if not idle >> p & 1]
    r.log("low while nobody drives", stuck, "pi", hex(idle_pi))
    for p in range(n):
        b.show(p, "low")
        low, low_pi = b.levels(), pi.get() if pi else 0
        b.show(p, "high")
        high_pi = pi.get() if pi else 0
        b.show(p, "off")
        with_p = [q for q in range(n) if q != p and idle >> q & 1 and not low >> q & 1]
        r.links[p] = [g for g in range(2, 28) if pi and high_pi >> g & 1 and not low_pi >> g & 1]
        r.pairs += [(p, q) for q in with_p if p < q]
        if with_p or r.links[p]:
            r.log("wire", r.label(p), "joins", [r.label(q) for q in with_p], "gpio", r.links[p])
    r.links = {p: g for p, g in r.links.items() if g}
    if not pi:
        if not r.pairs:
            raise Skip(f"no jumper wire between two pins of {r.board['pins'][0]} to {r.board['pins'][-1]}")
        return f"{len(r.pairs)} jumper wires, first joins {r.label(r.pairs[0][0])} and {r.label(r.pairs[0][1])}"
    back = 0
    for g in sorted({g for gs in r.links.values() for g in gs}):
        pi.mode(g, "in")
        pi.put(g, 0)
        pi.mode(g, "out")
        low = b.levels()
        pi.mode(g, "in")
        at = {p for p in range(n) if not low >> p & 1 and idle >> p & 1}
        if at == {p for p in r.links if g in r.links[p]}:
            back += 1
        else:
            r.log("gpio", g, "moves", [r.label(p) for p in at])
    known = r.board["pi"]
    moved = {r.label(p): r.links.get(p) for p in known if r.links.get(p) != [known[p]]}
    r.log("other than its documents say", moved)
    need(len(r.links) == len(known) and back == len(set(known.values())),
         f"{len(r.links)} of {len(known)} pins and {back} of {len(set(known.values()))} GPIO follow")
    swapped = f", {' and '.join(moved)} crossed" if moved else ""
    return f"{len(r.links)} pins and {back} GPIO follow{swapped}"


@check("loop", "uart_tx sends 48 random bytes over a wire to uart_rx at 115200, 460800 and 921600 baud, none wrong")
def loop(r):
    b, score = r.b, Score()
    a, z = r.pairs[0] if r.pairs else (0, 0)
    for baud in (115200, 460800, 921600):
        data, got = r.bytes(r.few(48, 16)), []
        r.fresh()
        b.show(a, "uo0")
        b.hear("ui0", z)
        rx = r.build("uart_rx", BIT=r.bit(baud))
        r.begin(rx, r.build("uart_tx", at=len(rx.code), BIT=r.bit(baud)))
        for i in range(0, len(data), 16):
            b.push(0, data[i:i + 16])
            got += b.drain(1, len(data[i:i + 16]))
        r.log("loop", baud, "sent", data.hex(), "got", bytes(v & 255 for v in got).hex())
        score.add(f"{baud} baud", bytes(got) == data)
    over = f"over a wire from {r.label(a)} to {r.label(z)}" if a != z else "over one pin of this board, no wire found"
    return score.end(f"0 bytes wrong, {over}")


def trace(seen):
    """recorded changes for our raw log and draw.py, clocks since a first one and levels in hex"""
    return " ".join(f"{t - seen[0][0]} {v:x}" for t, v in seen)


@check("edges", "every edge of 16 bytes by uart_tx at 921600 baud and 16 bytes by spi_ctrl is on its exact clock, seen by a recorder on this fpga")
def edges(r):
    b, bit, half = r.b, r.bit(921600), 15
    data = r.bytes(16)
    r.fresh()
    r.begin(r.build("uart_tx", BIT=bit))
    b.record()
    b.push(0, data[:8])
    b.push(0, data[8:])
    r.port.sleep(400 / 921600)
    seen = [(t, v >> 13 & 1) for t, v in b.recorded()]
    moves = [e for i, e in enumerate(seen) if i and e[1] != seen[i - 1][1]]
    odd, at = [], None
    for t, v in moves:
        if at is None or t - at >= 10 * bit:        # a new byte begins
            at = t
        if (t - at) % bit:
            odd.append(t - at)
    lines = [[1, 0, *[d >> i & 1 for i in range(8)], 1] for d in data]
    want = sum(a != z for bits in lines for a, z in zip(bits, bits[1:]))
    r.log("edges serial clocks and level", trace(seen))
    r.log("edges uart", len(moves), "of", want, "off their clock", odd)
    need(len(moves) == want and not odd, f"{len(moves)} of {want} serial edges came, {len(odd)} off")
    r.fresh()
    for i in (0, 1, 3):
        b.hear(f"uio{i}", 28 + i)
        b.show(28 + i, f"uio{i}")
    r.begin(r.build("spi_ctrl", HALF=half))
    b.record()
    r.spi(data)
    seen = b.recorded()
    rise = [t for (_, u), (t, v) in zip(seen, seen[1:]) if not u >> 3 & 1 and v >> 3 & 1]
    fall = [t for (_, u), (t, v) in zip(seen, seen[1:]) if u >> 3 & 1 and not v >> 3 & 1]
    high = [f - e for e, f in zip(rise, fall)]
    r.log("edges spi clocks and levels", trace([(t, v & 15) for t, v in seen]))
    r.log("edges spi", len(rise), "rises", "clocks high", sorted(set(high)), "from rise to rise",
          sorted({b - a for a, b in zip(rise, rise[1:])}))
    need(len(rise) == 128 and set(high) == {half}, f"{len(rise)} clocks, high for {sorted(set(high))}")
    return f"{len(moves)} serial and {len(rise) + len(fall)} SPI edges, none off"


@check("pads", "levels which leave this fpga on one clock for four of its pins come back within 1 clock of each other, 16 rises and 16 falls")
def pads(r):
    b, pins, apart = r.b, r.four(), {}
    r.fresh()
    b.play(bytes([0, 0, 32]))
    for i, pin in enumerate(pins):
        b.show(pin, f"play{i}")
        b.hear(f"uio{i}", pin)
    b.record()
    b.play(b"".join((40 << 4 | level).to_bytes(3, "big") for level in [15, 0] * 16))
    r.port.sleep(r.few(0.01, 0.0001))
    seen = b.recorded()
    r.log("pads clocks and levels", trace([(t, v & 15) for t, v in seen]))
    for up, name in ((1, "rises"), (0, "falls")):
        at = [[t for (_, u), (t, v) in zip(seen, seen[1:]) if (u ^ v) >> i & 1 and v >> i & 1 == up] for i in range(4)]
        need([len(a) for a in at] == [16] * 4, f"{[len(a) for a in at]} {name} came of 16")
        late = [[t - min(ts) for t in ts] for ts in zip(*at)]       # clocks of each wire after a first one
        r.log("pads", name, "clocks of each wire after a first one", late)
        apart[name] = max(map(max, late))
    need(max(apart.values()) <= 1, f"{apart} clocks apart")
    return ", ".join(f"{name} {n} clock{'s' * (n != 1)} apart" for name, n in apart.items())


def answers(seen):
    """for each frame, clocks from edge that ends its first byte to a next change of our chip's answer"""
    out, n, end, was = [], 0, None, seen[0][1]
    for t, v in seen[1:]:
        if was & 1 and not v & 1:       # select falls
            n, end = 0, None
            out.append(None)
        elif out and not v & 1:
            if end and out[-1] is None and (v ^ was) >> 2 & 1:
                out[-1] = t - end
            if v & ~was & 8:
                n += 1
                end = t if n == 8 else end
        was = v
    return out


@check("reply", "flash_guess gives first answer bit to command 05 at most 7 clocks after a last clock edge, in half of flash_plain's time or less, and reads status, id and 4 bytes right at a twelfth of our clock")
def reply(r):
    b, took = r.b, {}
    sck, miso, mosi, cs = r.four()
    at, data = r.rnd.randrange(128), bytes(v & 127 for v in r.bytes(4))
    frames = [b"\x05\0", b"\x9f\0\0\0", bytes([11, 0, 0, at, 0, 0, 0, 0, 0])]
    for name in ("flash_plain", "flash_guess"):
        r.fresh()
        for i, pin in enumerate((cs, mosi, miso, sck)):
            b.hear(f"uio{i}", pin)
        b.show(miso, "uio2")
        prog = r.build(name)
        prog.data.update({256 + at + i: v for i, v in enumerate(data)})
        r.begin(prog)
        b.part(cs, mosi, sck, miso, [b"\0"])
        b.record()
        got = b.part(cs, mosi, sck, miso, frames)
        seen = b.recorded()
        took[name] = answers(seen)[:2]
        r.log("reply", name, "clocks and levels", trace([(t, v & 15) for t, v in seen]))
        r.log("reply", name, "clocks", took[name], "gave", [g.hex() for g in got])
    slow, fast = took["flash_plain"][0], took["flash_guess"][0]
    need(slow and fast and fast <= 7 and 2 * fast <= slow, f"flash_guess took {fast} clocks, flash_plain {slow}")
    need([got[0][1:], got[1][1:], got[2][5:]] == [b"\0", b"\x01\x02\x15", data], "flash_guess gave a wrong byte")
    return f"{fast} clocks or {fast * 1e6 / b.khz:.0f} ns, flash_plain {slow} clocks or {slow * 1e6 / b.khz:.0f} ns"


# ---------------------------------------------------------------- serial chip of a board

@check("serial", "serial chip of this board sends 200 random bytes at 6 rates from 9600 to 921600 baud, and gets each back")
def serial(r):
    score = Score()
    for baud in (115200, 921600, 460800, 230400, 57600, 9600):
        data = r.bytes(r.few(200, 24 if baud > 9600 else 6))
        r.fresh()
        r.b.hear("ui0", SERIAL_IN)
        r.b.show(SERIAL_OUT, "uo0")
        rx = r.build("uart_rx", BIT=r.bit(baud))
        r.begin(rx, r.build("uart_tx", at=len(rx.code), swap=[("pull x, 0", "pull x, 1")], BIT=r.bit(baud)))
        got = r.talk(data, baud, back=len(data))
        r.log("serial", baud, "sent", data.hex(), "got", got.hex())
        wrong = sum(a != b for a, b in zip(data, got)) + len(data) - len(got)
        score.add(f"{baud} baud", not wrong)
    return score.end("0 bytes wrong")


@check("formats", "32 random bytes come back in each of 7E1, 7O1, 8E1, 8O1 and 8N2 at 115200 baud, with no parity error")
def formats(r):
    score = Score()
    for bits, parity, stop in ((7, "E", 1), (7, "O", 1), (8, "E", 1), (8, "O", 1), (8, "N", 2)):
        data = bytes(v & (1 << bits) - 1 for v in r.bytes(r.few(32, 12)))
        form = {"BIT": r.bit(115200), "BITS": bits, "PAR": {"N": 1, "E": 6, "O": 7}[parity]}
        r.fresh()
        r.b.hear("ui0", SERIAL_IN)
        r.b.show(SERIAL_OUT, "uo0")
        rx = r.build("uart_any_rx", **form)
        r.begin(rx, r.build("uart_any_tx", at=len(rx.code), swap=[("pull x, 0", "pull x, 1")], STOP=stop, **form))
        got = r.talk(data, 115200, back=len(data), bits=bits, parity=parity, stop=stop)
        r.log("formats", bits, parity, stop, "sent", data.hex(), "got", got.hex())
        score.add(f"{bits}{parity}{stop}", got == data)
    return score.end("5 formats, 0 bytes wrong")


@check("rate", "uart_guess finds each of 7 baud rates from 9600 to 460800, and 921600 too at a 60 MHz clock, and loses no byte")
def rate(r):
    right = 0
    bauds = [v for v in BAUDS if r.bit(v) >= 65]        # a bit needs that many clocks in this program
    for baud in r.rnd.sample(bauds, len(bauds)):
        data = r.bytes(12)
        r.fresh()
        r.b.hear("ui0", SERIAL_IN)
        r.begin(r.build("uart_guess"))
        r.talk(data, baud)
        got = r.b.drain(1, 13)
        r.log("rate", baud, "sent", data.hex(), "got", got)
        right += got == [r.bit(baud) >> 1, *data]
    need(right == len(bauds), f"{right} of {len(bauds)} rates right")
    return f"{right} of {len(bauds)} rates right"


# ---------------------------------------------------------------- parts on a board

@check("flash", "flash of this board gives one known maker and size 3 times, and 32 bytes read twice are equal")
def flash(r):
    b = r.b
    r.fresh()
    b.show(FLASH["cs"], "uio0")
    b.show(FLASH["mosi"], "uio1")
    b.show(FLASH["sck"], "uio3")
    b.hear("uio2", FLASH["miso"])
    b.show(FLASH["wp"], "high")
    b.show(FLASH["hold"], "high")
    r.begin(r.build("spi_ctrl", HALF=15))
    r.spi(b"\0")                                # first clocks after a load never reach this flash
    ids = [r.spi(b"\x9f\0\0\0\0\0")[1:] for _ in range(3)]
    first, again = (r.spi(b"\x03\0\0\0" + bytes(32))[4:] for _ in range(2))
    table = r.spi(b"\x5a\0\0\0\0" + bytes(8))[5:]
    r.log("flash ids", [i.hex() for i in ids], "start", first.hex(), "again", again.hex(), "table", table.hex())
    maker, size = ids[0][0], ids[0][2]
    need(len(set(ids)) == 1 and maker in MAKERS and size in r.board["flash"], f"id {ids[0].hex()}")
    need(first == again, "two reads differ")
    return f"{MAKERS[maker]}, id {ids[0][:3].hex()}, 64 bytes read"


def search(r, kind, leave=0, wait=1):
    """parts which probe.s finds, 1 for debug ports, 2 for a flash, 3 for i2c, with a bit for each wire to leave alone"""
    r.b.push(0, [kind | leave << 8])
    out = []
    while True:
        got = r.b.drain(1, 1, wait)
        if got == [0]:
            return out
        got += r.b.drain(1, 3)
        need(len(got) == 4, f"probe stopped with {got}")
        out.append(got)


def part_in_words(r, got, pins):
    """a part which probe.s found on these pins"""
    kind, wires, low, high = got
    at = [wires >> 4 * i & 15 for i in range(4)]
    on = [r.label(pins[i]) if i < 8 else "no wire" for i in at]
    if kind == 1:                               # once for each chip of a chain, from tdo on
        ident = f"id 0x{high:04x}{low:04x}" if low | high else "a chip without an id"
        return f"jtag port, tck on {on[0]}, tms on {on[1]}, tdo on {on[2]}, tdi on {on[3]}, {ident}"
    if kind == 2:
        return f"swd port, clock on {on[0]}, data on {on[1]}, id 0x{high:04x}{low:04x}"
    if kind == 3:
        return f"spi flash by {MAKERS.get(high, 'an unknown maker')}, clock on {on[0]}, select on {on[1]}, mosi on {on[2]}, " \
               f"miso on {on[3]}, id {high:02x}{low:04x}"
    return f"i2c part, clock on {on[0]}, data on {on[1]}, address 0x{low:02x}"


@check("silent", "probe finds flash of this board, a part which never speaks first, on 4 of 8 wires in random order, and tells each wire, maker and size, 4 times and nothing else")
def silent(r):
    b, pins, score, ids = r.b, [FLASH[k] for k in ("sck", "cs", "mosi", "miso")], Score(), set()
    for _ in range(r.few(4, 1)):
        r.fresh()
        b.show(FLASH["wp"], "high")
        b.show(FLASH["hold"], "high")
        b.part(pins[1], pins[2], pins[0], pins[3], [b"\0"])     # first clocks after a load never reach this flash
        order = r.rnd.sample(range(8), 8)
        for wire, pin in zip(order, [*pins, *r.four()]):
            b.join(f"uio{wire}", pin)
        r.begin(r.build("probe"))
        if not r.real:
            r.port.world.do("flash")
        got = search(r, 2, r.few(0, sum(1 << w for w in order[5:])))    # fewer orders in simulation
        if not r.real:          # a wrong order of wires must never write a flash
            heard = bytes.fromhex(r.port.world.do("flash").strip("-"))
            r.log("silent", "commands which reached a model of this flash", heard.hex(" "))
            need(set(heard) <= {0x9F, 0x00, 0xFF}, f"a flash heard {heard.hex(' ')}")
        r.log("silent", "clock, select, mosi and miso on wires", order[:4], "found", [[hex(v) for v in g] for g in got])
        want = 3, sum(w << 4 * i for i, w in enumerate(order[:4]))
        ok = [tuple(g[:2]) for g in got] == [want] and got[0][3] in MAKERS and got[0][2] & 255 in r.board["flash"]
        score.add("flash found", ok)
        ids.update((maker, low) for _, _, low, maker in got)
    text = score.end()
    need(len(ids) == 1, "ids differ")
    maker, low = ids.pop()
    return f"{MAKERS[maker]} {text} times, id {maker:02x}{low:04x}"


@check("phy", "one of 32 addresses answers 0x2000 and then 0x5C9x or 0x5CAx, both ids of a DP83848 ethernet part")
def phy(r):
    if not r.board["phy"]:
        raise Skip("no ethernet part on this board")
    b, here = r.b, {}
    r.fresh()
    b.show(PHY["reset"], "low")
    r.port.sleep(r.few(0.01, 0.0001))
    b.show(PHY["reset"], "high")
    r.port.sleep(r.few(0.3, 0.0001))
    b.show(PHY["mdc"], "uio2")
    b.join("uio3", PHY["mdio"])
    r.begin(r.build("mdio_ctrl", HALF=12))

    def read(at, reg):
        b.push(0, [0x6000 | at << 7 | reg << 2])
        got = b.drain(1, 2)
        return got[1] if len(got) == 2 and got[0] == 0 else None

    for at in range(32):
        one = read(at, 2)
        if one is not None and one != 0xFFFF:
            here[at] = [one] + [read(at, reg) for reg in (3, 0, 1, 16)]
    r.log("phy", {at: [f"{v:04x}" if v is not None else None for v in regs] for at, regs in here.items()})
    good = [at for at, v in here.items() if v[0] == 0x2000 and (v[1] or 0) & 0xFFF0 in (0x5C90, 0x5CA0)]
    need(len(good) == 1, f"addresses {sorted(here)} answer")
    return f"address {good[0]}, id {here[good[0]][0]:04x} {here[good[0]][1]:04x}"


# ---------------------------------------------------------------- parts plugged in at a desk

@check("usb", "this computer finds our chip as USB keyboard 1209:0001, and turns its Caps Lock light on and off after 2 key presses")
def usb(r):
    b, seen = r.b, []
    if len(r.board["pins"]) <= USB["pull"]:
        raise Skip("no socket for a USB cable")
    plus, minus, pull = [r.label(USB[k]) for k in ("plus", "minus", "pull")]
    r.fresh()
    for level in ("low", "high"):
        b.show(USB["pull"], level)
        seen.append(b.levels() >> USB["minus"] & 1)
    if seen != [0, 1]:
        raise Skip(f"no 1.5 k resistor from {pull} to {minus}, where a USB cable goes to {plus} and {minus}")
    b.show(USB["pull"], "off")
    b.polynomial(0, 0x14)
    b.join("uio0", USB["plus"])
    b.join("uio1", USB["minus"])
    b.show(USB["pull"], "uo0")
    r.begin(r.build("usb_kbd"))
    need(r.usb.finds(0x1209, 1, 15), "this computer lists no keyboard 1209:0001")
    r.usb.turn(2)
    lights = b.drain(1, 64) or [0]
    for _ in range(2):
        b.push(0, [0, 0, 0x39, 0, 0, 0, 0, 0])
        r.usb.turn(0.2)
        b.push(0, [0] * 8)
        r.usb.turn(0.5)
        lights += b.drain(1, 1, wait=r.port.long)
    r.log("usb lights", lights)
    caps = [v >> 1 & 1 for v in lights[-3:]]
    need(len(caps) == 3 and caps[0] == caps[2] != caps[1], f"its light bytes were {lights}")
    r.fresh()
    return "found, light went on and off"


@check("ps2", "a USB keyboard on this board, which speaks PS/2 to our chip, answers echo with 0xee and takes a light on and off")
def ps2(r):
    b = r.b
    if not r.board["ps2"]:
        raise Skip("no such socket on this board")
    r.fresh()
    b.join("uio2", PS2["clock"])
    b.join("uio3", PS2["data"])
    r.begin(r.build("ps2_host"))
    got = []
    for byte in (0xEE, 0xED, 4, 0xED, 0):       # echo, then lights with caps lock on, then off
        b.push(0, [byte])
        got.append(b.drain(1, 2, wait=r.port.long))
        r.port.sleep(r.few(0.5, 0.001))         # long enough to see its light
    r.log("ps2 answers", got)
    if got[0] == [0x800]:
        raise Skip("no USB keyboard in socket of this board")
    need(got == [[0x400, 0xEE]] + [[0x400, 0xFA]] * 4, f"answers were {got}")
    return "echo right, 4 light commands taken"


# ---------------------------------------------------------------- controllers of a raspberry pi

def join_i2c(r, scl="uio2", sda="uio3"):
    r.pi.free()
    r.b.join(scl, r.of_pi(r.pi.scl))
    r.b.join(sda, r.of_pi(r.pi.sda))
    r.pi.mode(r.pi.sda, "alt")
    r.pi.mode(r.pi.scl, "alt")


def join_spi(r, cs="uio0", mosi="uio1", miso="uio2", sck="uio3"):
    r.pi.free()
    pins = [r.of_pi(g) for g in (8, 10, 11)]
    for g in (7, 8, 9, 10, 11):
        r.pi.mode(g, "alt")
    for wire, pin in zip((cs, mosi, sck), pins):
        r.b.hear(wire, pin)
    if miso:
        r.b.show(r.of_pi(9), miso)


@check("i2c", "Raspberry Pi's own I2C controller writes and reads 100 random registers of i2c_regs, none wrong", pi=True)
def i2c(r):
    r.fresh()
    r.begin(r.build("i2c_regs"))
    join_i2c(r)
    held, wrong = {}, 0
    nobody = r.pi.i2c(0x51, b"\0", 1)
    need(nobody is None, "an answer came at address 0x51, where nobody lives")
    n, short = r.few(100, 10), 0
    for i in range(1, n + 1):
        if i % 20 == 1:
            r.b.record()        # so a miss comes with its own levels
        reg, v = r.rnd.randrange(16), r.rnd.randrange(256)
        ok = r.pi.i2c(0x50, bytes([reg, v])) is not None
        held[reg] = v
        look = r.rnd.choice(sorted(held))
        got = r.pi.i2c(0x50, bytes([look]), 1)
        wrong += not ok or got != [bytes([held[look]])]
        r.log("i2c write", reg, v, ok, "read", look, got and got[0].hex(), "held", held[look])
        if i % 20 == 0 or i == n:
            short += r.pulses(2, 3)
            need(not wrong, f"{wrong} of {i} wrong")
    return f"0 of {n} wrong at {r.pi.khz} kHz, {short} pulses of at most 50 ns had no effect"


@check("eeprom", "Raspberry Pi writes a random image into i2c_eeprom in pages of 8 bytes, and reads all of it back in two halves", pi=True)
def eeprom(r):
    r.fresh()
    r.begin(r.build("i2c_eeprom", BUSY=max(1, round(5 * r.b.khz / 60000)) if r.real else 1))
    join_i2c(r)
    size = r.few(256, 24)
    image, polls = r.bytes(size), 0
    for at in range(0, size, 8):
        for _ in range(100):
            if r.pi.i2c(0x50, bytes([at]) + image[at:at + 8]) is not None:
                break
            polls += 1
        else:
            raise Fail(f"no answer for a page at {at}")
    short = 0
    for at in (0, size // 2):
        r.b.record()
        for _ in range(100):
            got = r.pi.i2c(0x50, bytes([at]), size // 2)
            if got is not None:
                break
            polls += 1
        want = image[at:at + size // 2]
        r.log("eeprom from", at, "sent", want.hex(), "got", got and got[0].hex(), "busy polls", polls)
        short += r.pulses(2, 3)
        need(got == [want], f"image differs in its half from {at}")
    need(polls > 0, "never busy, so pages were not written as a real part does")
    return f"{size} bytes equal, busy {polls} times, {short} pulses of at most 50 ns had no effect"


@check("spi", "Raspberry Pi's own SPI controller writes and reads random registers of spi_regs at 4 rates up to 1 MHz, none wrong", pi=True)
def spi(r):
    r.fresh()
    r.begin(r.build("spi_regs"))
    join_spi(r)
    wrong = n = 0
    for hz in (100000, 250000, 500000, 1000000):
        for _ in range(r.few(25, 2)):
            at, data = r.rnd.randrange(16), r.bytes(r.rnd.randrange(1, 9))
            r.pi.spi(bytes([at]) + data, hz)
            got = r.pi.spi(bytes([at | 0x80]) + bytes(len(data)), hz)[1:]
            r.log("spi", hz, "register", at, "sent", data.hex(), "got", got.hex())
            wrong += got != data
            n += 1
    need(not wrong, f"{wrong} of {n} frames wrong")
    return f"0 of {n} frames wrong"


@check("flash-copy", "Raspberry Pi reads id 010215 of flash_guess, writes 16 bytes and reads all back at 1 MHz, twice", pi=True)
def flash_copy(r):
    r.fresh()
    r.begin(r.build("flash_guess"))
    join_spi(r)
    hz = 1000000
    for turn in range(2):
        ident = r.pi.spi(b"\x9f\0\0\0", hz)[1:]
        at, data = r.rnd.randrange(16) * 16, r.bytes(16)
        r.pi.spi(b"\x06", hz)
        status = r.pi.spi(b"\x05\0", hz)[1]
        r.pi.spi(bytes([2, 0, 0, at]) + data, hz)
        r.port.sleep(r.few(0.005, 0.0001))
        plain = r.pi.spi(bytes([3, 0, 0, at]) + bytes(16), hz)[4:]
        fast = r.pi.spi(bytes([11, 0, 0, at, 0]) + bytes(16), hz)[5:]
        r.log("flash-copy", turn, "id", ident.hex(), "status", status, "sent", data.hex(), plain.hex(), fast.hex())
        need(ident == b"\x01\x02\x15", f"id {ident.hex()}")
        need(status & 2, "write enable was lost")
        need(plain == data and fast == data, "bytes differ")
    return "id 010215, 32 bytes equal by two read commands"


TAP = ["transport select jtag", "jtag newtap chip cpu -irlen 4 -expected-id 0x4ba09477"]
DAP = ["transport select swd", "swd newdap chip cpu -expected-id 0x2ba01477",
       "dap create chip.dap -chain-position chip.cpu", "target create chip.mem mem_ap -dap chip.dap -ap-num 0"]
MEMORY = 0x20000200         # bytes of swd_mem behind all words of its own


def openocd(*commands, then=()):
    """words which start a stock debugger with these commands and no file of its own"""
    return ["openocd", *[w for c in (*commands, "init", *then, "shutdown") for w in ("-c", c)]]


def by_socket(act, *commands, then=()):
    """what openocd says while it moves pins through a local socket, act(letter) gives a level where a letter wants one"""
    version = look.tool(["openocd", "--version"])[1]
    dot = "_" if re.search(rb"0\.1[01]\.", version) else " "     # names of its commands before 0.12
    with socket.create_server(("127.0.0.1", 0)) as door, tempfile.TemporaryFile("w+") as said:
        ocd = subprocess.Popen(openocd("adapter driver remote_bitbang", f"remote_bitbang{dot}host 127.0.0.1",
                                       f"remote_bitbang{dot}port {door.getsockname()[1]}", *commands, then=then),
                               stdout=said, stderr=said)
        door.settimeout(10)
        try:
            wire = door.accept()[0]
            wire.settimeout(60)
            while True:
                got = wire.recv(4096)
                if not got or got == b"Q":
                    break
                wire.sendall(b"".join(b"%d" % v for v in map(act, got.decode()) if v is not None))
            wire.close()
            ocd.wait(10)
        except (TimeoutError, subprocess.TimeoutExpired):
            pass
        finally:
            ocd.kill()
            ocd.wait()
        said.seek(0)
        return said.read()


@check("jtag", "OpenOCD, a stock debugger, reads id 0x4ba09477 of jtag_tap by pins of a Raspberry Pi", pi=True)
def jtag(r):
    if not shutil.which("openocd"):
        raise Skip("openocd is not installed")
    pi, (tms, tdi, tdo, tck) = r.pi, (19, 21, 20, 18)
    r.of_pi(tck)
    r.fresh()
    pi.free()
    for g, wire in ((tms, "uio0"), (tdi, "uio1"), (tck, "uio3")):
        pi.put(g, 0)
        pi.mode(g, "out")
        r.b.hear(wire, r.of_pi(g))
    r.b.show(r.of_pi(tdo), "uio2")
    r.begin(r.build("jtag_tap"))

    def act(c):
        if c in "01234567":
            pi.put(tms, int(c) >> 1 & 1)
            pi.put(tdi, int(c) & 1)
            pi.put(tck, int(c) >> 2)
            pi.pace()
        elif c == "R":
            return pi.get() >> tdo & 1

    text = by_socket(act, *TAP)
    r.log("jtag", *[repr(t) for t in text.splitlines()])
    need("tap/device found: 0x4ba09477" in text and "UNEXPECTED" not in text, "no id, its words are in our log")
    return "id 0x4ba09477"


@check("swd", "OpenOCD finds swd_mem by id 0x2ba01477, switches its power on, fills 224 bytes of memory with random words and reads all back with none wrong, by two pins of a Raspberry Pi", pi=True)
def swd(r):
    if not shutil.which("openocd"):
        raise Skip("openocd is not installed")
    pi, (clock, data) = r.pi, r.pi.swd
    r.of_pi(clock)
    r.fresh()
    pi.free()
    r.b.hear("uio2", r.of_pi(clock))
    r.b.join("uio3", r.of_pi(data))
    r.begin(r.build("swd_mem"))
    words = [r.rnd.getrandbits(32) for _ in range(r.few(56, 8))]
    then = [f"write_memory {MEMORY:#x} 32 {{{' '.join(map(hex, words))}}}",
            f'echo "memory [read_memory {MEMORY:#x} 32 {len(words)}]"']
    if pi.real:
        pi.release()
        said = [look.tool(openocd(*way, *DAP, then=then), 25)[1].decode(errors="replace")
                for way in swd_ways(pi.chip(), clock, data, pi.drivers)]
    else:
        said = [by_socket(debugger(pi, clock, data), *DAP, then=then)]
    for text in said:
        r.log("swd", *[repr(t) for t in text.splitlines()])
    if all("interface was not found" in t or "adapter doesn't support" in t for t in said):
        raise Skip("this openocd has no driver for two pins")
    text = max(said, key=lambda t: "SWD DPIDR" in t)
    need("SWD DPIDR 0x2ba01477" in text, "no id, its words are in our log")
    got = [int(w, 16) for row in re.findall(r"^memory (.*)$", text, re.M) for w in row.split()]
    need(got == words, f"openocd read {sum(a == b for a, b in zip(got, words))} of {len(words)} words right")
    held = r.b.read(MEMORY >> 1 & 511, 2 * len(words))
    need(held == [h for w in words for h in (w & 0xFFFF, w >> 16)], "our chip holds other words")
    rises = [t for (t, v), (_, was) in zip(r.b.recorded()[1:], r.b.recorded()) if v & ~was & 4]
    khz = r.b.khz / sorted(b - a for a, b in zip(rises, rises[1:]))[len(rises) // 2]
    return f"id 0x2ba01477, {4 * len(words)} bytes written and read with none wrong, clock near {khz:.0f} kHz"


def swd_ways(chip, clock, data, drivers):
    """commands for each driver of openocd which can move two pins of a raspberry pi"""
    return [[f"adapter driver {name}", f"adapter gpio swclk {clock} -chip {chip}", f"adapter gpio swdio {data} -chip {chip}",
             "adapter speed 100"] for name in drivers]


def debugger(pi, clock, data):
    """moves two pins as openocd says, by letters which its newer versions send for swd"""
    pi.put(data, 1)
    pi.put(clock, 0)
    pi.mode(clock, "out")
    pi.mode(data, "out")

    def act(c):
        if c in "Oo":
            pi.mode(data, "out" if c == "O" else "in")
        elif c in "defg":
            pi.put(data, "defg".index(c) & 1)
            pi.put(clock, "defg".index(c) >> 1)
            pi.pace()
        elif c == "c":
            return pi.get() >> data & 1
    return act


# ---------------------------------------------------------------- unknown senders

def name_uart(r, turn):
    wire, baud = r.rnd.randrange(4), BAUDS[turn % 8]
    data = r.bytes(r.few(20, 14))
    r.b.hear(f"uio{wire}", SERIAL_IN)
    r.begin(r.build("identify"))
    r.b.record()
    r.talk(data, baud, after=r.silence())
    return ("uart", wire, baud, False), list(data), f"uart at {baud} baud on uio{wire}"


def name_spi(r, turn):
    order, mode = r.rnd.sample(range(4), 4), turn % 4
    hz = r.rnd.choice([100000, 250000, 500000, 1000000])
    frames = [bytes([r.rnd.randrange(2, 254), *r.bytes(r.rnd.randrange(4))]) for _ in range(5)]
    cs, sck, mosi, miso = order
    join_spi(r, f"uio{cs}", f"uio{mosi}", None, f"uio{sck}")
    r.b.hear(f"uio{miso}", r.of_pi(9))
    r.pi.spi(b"\0", hz, mode)                   # leaves a clock at its level of this mode
    r.begin(r.build("identify"))
    r.b.record()
    for f in frames:
        r.pi.spi(f, hz, mode)
    return ("spi", cs, sck, mosi, int(mode in (0, 3))), [v for f in frames for v in f], \
        f"spi mode {mode} at {hz // 1000} kHz, select uio{cs} clock uio{sck} data uio{mosi}"


def name_i2c(r, turn):
    scl, sda = r.rnd.sample(range(4), 2)
    ident = r.build("identify")
    # i2c_regs answers on two other wires from one free slot, so without its filters, its registers above tables of identify
    regs = r.build("i2c_regs", at=len(ident.code), swap=[
        ("clean net0, uio2, STILL", ""), ("clean net1, uio3, STILL", ""), ("net0", "uio4"), ("net1", "uio5"),
        ("uio3", "uio5"), ("st x, [z]", "st x, [z+64]"), ("ld io, [z]", "ld io, [z+64]")])
    join_i2c(r, "uio4", "uio5")
    r.b.hear(f"uio{scl}", r.of_pi(r.pi.scl))
    r.b.hear(f"uio{sda}", r.of_pi(r.pi.sda))
    r.begin(regs, ident)
    r.b.record()
    reg, data = r.rnd.randrange(12), r.bytes(3)
    ok = r.pi.i2c(0x50, bytes([reg]) + data) is not None
    got = r.pi.i2c(0x50, bytes([reg]), 3)
    r.log("names", "i2c_regs gave", got, "for", data.hex(), "" if ok else "and no answer to a write")
    say = [0x200 | 0xA0 << 1, reg << 1, *[v << 1 for v in data], 0x200 | 0xA0 << 1, reg << 1,
           0x200 | 0xA1 << 1, *[v << 1 for v in data]]
    say[-1] |= 1
    return ("i2c", scl, sda), say, f"i2c, clock uio{scl} data uio{sda}"


@check("names", "identify names protocol, wires and rate of each unknown sender and loses no byte, 8 serial, then 8 SPI and 8 I2C where a Raspberry Pi has those wires", limit=120)
def names(r):
    kinds = [name_uart] + [name_spi] * r.wired(8, 9, 10, 11)
    if r.pi and r.wired(r.pi.sda, r.pi.scl):
        kinds.append(name_i2c)
    score = Score()
    for turn in range(8):
        for kind in kinds:
            if not r.real and turn >= 4 and kind is not name_uart:
                continue
            r.fresh()
            want, data, what = kind(r, turn)
            got, words = told(r, len(data))
            ok = got == want and words == data
            r.log("names", what, "said", got, "right" if ok else "wrong", "sent", data, "got", words)
            score.add(want[0], ok)
            if not ok:
                r.miss(words)
            r.lamps(NINE.index(got[0]) if got else 0)
    return score.end()


# half times of nine.s for a keyboard, and rates which its table gets at 30 mhz
KEYS = [("mov p, 3300", "mov p, 1650"), ("mov q, 3600", "mov q, 1800"), ("claim x set 15", "claim x set 14")]
HALF = {5: 38400, 11: 100000, 13: 83333, 16: 31250}


def nine_program(r):
    """nine.s for devices at their real speed, whatever our clock is"""
    if r.b.khz >= 60000:
        return r.build("nine")
    prog = r.build("nine", swap=KEYS)
    prog.data.update({at: r.bit(rate) for at, rate in HALF.items()})
    return prog


def usual(r, clocks):
    """rate of bits which take so many clocks, a usual one if this is within 1%"""
    exact = r.b.khz * 1000 / clocks
    near = min(USUAL, key=lambda v: abs(v - exact))
    return near if abs(near - exact) < exact / 100 else round(exact)


def nine_uart(r, place):
    wire, baud, data = r.rnd.randrange(4), usual(r, r.nine.data[place]), r.bytes(40)
    r.b.hear(f"uio{wire}", SERIAL_IN)
    yield f"serial at {baud} baud on uio{wire}"
    r.talk(data, baud, after=r.silence())
    yield ("uart", wire, wire, place, 0), list(data)


def nine_live(r, place):
    """a rate whose bits last longer than a recording counts, so only bytes which begin after a name must be right"""
    wire, baud = r.rnd.randrange(4), usual(r, r.nine.data[place])
    r.b.hear(f"uio{wire}", SERIAL_IN)
    yield f"slow serial at {baud} baud on uio{wire}"

    def part():
        data = r.bytes(14)                      # a queue has room for a name, wires and 14 bytes
        r.talk(data, baud)
        return data, r.b.drain(1, 16, r.port.gap)

    sent, got = b"", []
    while len(got) < 2 and len(sent) < 2800:    # a round gets twice as long in each pass, and 713 bytes were needed once
        data, words = part()
        sent, got = sent + data, got + words
    got += r.b.drain(1, 64, r.few(1, 0.005))    # words of its recording, until none came for a while
    r.log("nine", "a name came after", len(sent), "bytes", sent.hex(), "words of its recording", got[2:])
    after = [part() for _ in range(3)]
    yield ("uart", wire, wire, place, 0), [v for data, _ in after for v in data], got[:2] + sum((words for _, words in after), [])


def nine_flash(r, _):
    order = r.rnd.sample(range(4), 4)
    for wire, part in zip(order, ("cs", "sck", "mosi", "miso")):
        r.b.hear(f"uio{wire}", FLASH[part])
    r.b.show(FLASH["wp"], "high")
    r.b.show(FLASH["hold"], "high")
    pins = [FLASH[k] for k in ("cs", "mosi", "sck", "miso")]
    r.b.part(*pins, [b"\0"])                    # first clocks after a load never reach this flash
    cs, sck, mosi, _ = order
    yield f"flash of this board, select uio{cs} clock uio{sck} data uio{mosi}"
    frames = [b"\x9f\0\0\0", b"\x05\0", bytes([3, 0, r.rnd.randrange(256), r.rnd.randrange(256), 0, 0]), b"\x9f\0\0\0"]
    frames = r.rnd.sample(frames, 4)
    got = r.b.part(*pins, frames)
    r.log("nine", "flash gave", [g.hex() for g in got])
    yield ("spi", sck, mosi, cs + 20, 0), marked(frames)


def nine_spi(r, mode):
    order = r.rnd.sample(range(4), 4)
    hz = r.rnd.choice([100000, 250000, 500000, 1000000])
    frames = [bytes([r.rnd.randrange(2, 254), *r.bytes(r.rnd.randrange(4))]) for _ in range(5)]
    cs, sck, mosi, miso = order
    join_spi(r, f"uio{cs}", f"uio{mosi}", None, f"uio{sck}")
    r.b.hear(f"uio{miso}", r.of_pi(9))
    r.pi.spi(b"\0", hz, mode)                   # leaves a clock at its level of this mode
    yield f"Raspberry Pi, spi mode {mode} at {hz // 1000} kHz, select uio{cs} clock uio{sck} data uio{mosi}"
    for f in frames:
        r.pi.spi(f, hz, mode)
    yield ("spi", sck, mosi, cs + 20, int(mode in (1, 2))), marked(frames)


def marked(frames):
    """bytes as nine.s tells these, first one of each frame has bit 15 set"""
    return [v | 0x8000 * (i == 0) for f in frames for i, v in enumerate(f)]


def start_nine(r, prog):
    r.load(prog)
    r.b.polynomial(1, 0x4CD1)
    r.b.start()


def nine_said(got):
    """name, wires of clock and data, then a third wire or place of a rate, and bit 15"""
    if len(got) < 2 or got[0] >= len(NINE):
        return None
    w = got[1]
    return NINE[got[0]], (w >> 10 & 31) - 20, (w >> 5 & 31) - 20, w & 31, w >> 15


def in_words(r, said, table, pins):
    """what nine.s said about a sender on these pins"""
    kind, clock, data, last, turned = said
    clock, data, third = [r.label(pins[i]) if 0 <= i < 4 else "" for i in (clock, data, last - 20)]
    if kind in ("uart", "can"):
        return f"{'inverted ' * turned}{kind} at {usual(r, table[last])} baud on {data}"
    return {"spi": f"spi, select on {third}, clock on {clock}, data on {data}, read on a {'fall' if turned else 'rise'}",
            "i2c": f"i2c, clock on {third}, data on {data}",
            "jtag": f"jtag, tck on {clock}, tms on {data}, tdo on {third}",
            "usb": f"usb, d+ on {data}, d- on {clock}",
            "ethernet": f"ethernet on {data}"}.get(kind, f"{kind}, clock on {clock}, data on {data}")


def traffic(kind, words):
    """words behind a name as text, with a bar before each message"""
    if kind in ("ethernet", "jtag", "swd"):     # words of 16 bits
        return " ".join(f"{w:04x}" for w in words)
    if kind == "uart":
        return f"{bytes(words).hex(' ')}  {''.join(chr(w) if 32 <= w < 127 else '.' for w in words)}"
    out = []
    for w in words:
        text = f"{w & 255:02x}"
        if kind == "i2c":                       # a byte and its answer
            text = f"{w >> 1 & 255:02x}{' no' * (w & 1)}"
        elif kind == "can" and w >> 15:
            text = f"{'long ' * (w >> 14 & 1)}id {w & 0x7FF:03x}"
        out.append("| " * (w >> 15) + text)
    return " ".join(out)


@check("nine", "nine picks each sender out of nine protocols with its wires and rate, on wires in a random order, and loses no byte, 12 serial rates, 3 slower ones where a name comes within 2,800 bytes and 42 bytes sent after a name count, 4 talks of this board with its flash, and 4 SPI modes where a Raspberry Pi has those wires", limit=300)
def nine(r):
    r.nine = nine_program(r)
    slow = [i for i in NINE_RATES if r.nine.data[i] > 6250]
    rates = [i for i in NINE_RATES if i not in slow]
    if not r.real:
        rates = [*([5, 16] if r.b.khz < 60000 else r.rnd.sample(range(5), 2)), r.rnd.choice([9, 10])]
    turns = [(nine_uart, i) for i in rates]
    turns += [(nine_live, i) for i in (slow if r.real else [4])]        # a slow rate takes too long in simulation
    turns += [(nine_flash, i) for i in range(r.few(4, 2))]
    turns += [(nine_spi, i) for i in (range(4) if r.real else r.rnd.sample(range(4), 1)) if r.wired(8, 9, 10, 11)]
    score = Score()
    for kind, i in turns:
        r.fresh()
        talk = kind(r, i)
        what = next(talk)
        start_nine(r, r.nine)
        r.b.record()
        want, data, *got = next(talk)
        got = got[0] if got else r.b.drain(1, 2 + len(data), r.few(r.port.long, 5000 / r.b.khz))    # a rare rate comes last
        said = nine_said(got)
        ok = said == want and got[2:] == data
        r.log("nine", what, "said", said, "right" if ok else "wrong", "sent", data, "got", got[2:])
        score.add({nine_uart: "serial", nine_live: "slow serial", nine_flash: "flash", nine_spi: "Raspberry Pi"}[kind], ok)
        if not ok:
            r.miss(got)
        r.lamps(NINE.index(said[0]) if said else 0)
    return score.end()


def in_order(w):
    """wires of a sender in order of pins which play it, an acorn has two real pads first and then two wires inside

    a rise passes both pads of a real acorn one clock before a fall, so clock and select go there and data goes inside
    """
    data = [int(v) for v in w["words"]]
    if w["kind"] == "ethernet":             # its bits last 3 clocks, too short for such a pad
        return [v for v in range(4) if v not in data] + data
    clock = [] if w["clock"] is None else [w["clock"]]
    third = [w["last"] - 20] if w["kind"] in ("spi", "i2c") else []
    return list(dict.fromkeys([*clock, *third, *data, *range(4)]))


@check("played", "nine names each sender with its wires and rate and tells all words right, for all 9 protocols of test/test_nine.py which this board plays on 4 of its pins, over again if no name came, 30 times at most for ethernet and 8 for others", limit=300)
def played(r):
    b, waves = r.b, json.loads(asset("waves.json"))
    for w in waves:
        w["entries"] = bytes.fromhex(w["play"])
        w["clocks"] = sum(int.from_bytes(w["entries"][i:i + 3], "big") >> 4 for i in range(0, len(w["entries"]), 3))
    if not r.real and not os.environ.get("LONG"):       # shortest of each kind, for about a minute of simulation
        def cost(w):
            return w["clocks"] + 10 * r.bit(b.baud) * len(w["entries"])
        first, spent = {}, 0
        for w in sorted(waves, key=cost):
            if w["kind"] not in first and spent + cost(w) < 4000000:
                first[w["kind"]], spent = w, spent + cost(w)
        waves = list(first.values())
    elif not r.real:                                    # all of these, in several simulations at once
        waves = waves[int(os.environ.get("PART") or 0)::int(os.environ.get("PARTS") or 1)]
    score = Score()
    for w in r.rnd.sample(waves, len(waves)):
        r.fresh()
        b.play(bytes([0, 0, 32 | w["idle"]]))
        order = in_order(w)
        for i, pin in zip(order, r.four()):
            b.show(pin, f"play{i}")
            b.hear(f"uio{i}", pin)
        start_nine(r, r.build("nine"))
        b.record()
        b.play(w["entries"])
        # first frames of ethernet go by before a name, and its first 7 words are told of each
        frames = w["kind"] == "ethernet"
        n = 7 if frames else len(next(iter(w["words"].values())))
        # its frames come in close order, since nine loses a short one after a long rest
        wait = w["clocks"] / (1000 * b.khz) + (0.003 if frames else r.port.long)
        got, plays = b.drain(1, 2 + n, wait), 1
        while len(got) < 2 + n and plays < (30 if frames else 8):
            b.again()
            got, plays = got + b.drain(1, 2 + n - len(got), wait), plays + 1
        said = nine_said(got)
        sent = w["words"].get(str(said[2]), []) * plays if said else []
        at = next((i for i in range(len(sent) - n + 1) if sent[i:i + n] == got[2:]), None)
        ok = at is not None and (at == 0 or frames or plays > 1) and said[0] == w["kind"] and \
            said[4] == w["turned"] and w["clock"] in (None, said[1]) and w["last"] in (None, said[3])
        r.log("played", w["kind"], w["seed"], "in order", order, "said", said, "right" if ok else "wrong", "after", plays,
              "plays, word", at, "sent", w["words"], "got", got[2:])
        score.add(w["kind"], ok)
        if not ok:
            r.miss(got)
        r.lamps(NINE.index(said[0]) if said else 0)
    score.right = dict(sorted(score.right.items()))
    return score.end()


@check("listen", "identify names SPI and its wires while a Raspberry Pi reads flash of this board, and hears each byte", pi=True)
def listen(r):
    b = r.b
    r.fresh()
    r.pi.free()
    if [r.of_pi(g) for g in (8, 10, 9, 11)] != [0, 1, 2, 3]:
        raise Skip("SPI of this Raspberry Pi is not on JA1 to JA4")
    for g in (7, 8, 9, 10, 11):
        r.pi.mode(g, "alt")
    b.show(FLASH["cs"], "pin0")
    b.show(FLASH["mosi"], "pin1")
    b.show(FLASH["sck"], "pin3")
    b.show(2, "flash")
    order = r.rnd.sample(range(4), 4)
    for wire, part in zip(order, ("cs", "sck", "mosi", "miso")):
        b.hear(f"uio{wire}", FLASH[part])
    hz = 500000
    r.pi.spi(b"\0", hz)
    r.begin(r.build("identify"))
    frames = [b"\x9f\0\0\0", b"\x03\0\0\x10\0\0", b"\x05\0", b"\x9f\0\0\0"]
    got = [r.pi.spi(f, hz) for f in frames]
    name, words = told(r, sum(map(len, frames)))
    r.log("listen", "flash gave", [g.hex() for g in got], "said", name, "heard", words)
    need(got[0][1] in MAKERS and got[0] == got[3], f"flash gave {got[0].hex()} to a Raspberry Pi")
    cs, sck, mosi, _ = order
    need(name == ("spi", cs, sck, mosi, 1), f"said {name}")
    need(words == [v for f in frames for v in f], "a byte is wrong")
    return f"flash id {got[0][1:].hex()}, {len(words)} bytes heard right"


@check("digits", "number names 10 of 10 drawn digits, and calls 4 of 4 other drawings none, each sent as 40 serial bytes", limit=120)
def digits(r):
    score = Score()
    for i in r.rnd.sample(range(14), 14):
        wire, baud = r.rnd.randrange(4), r.rnd.choice([115200, 230400, 460800])
        r.fresh()
        r.b.hear(f"uio{wire}", SERIAL_IN)
        r.begin(r.build("number"))
        r.b.record()
        r.talk(b"hi chip " + DRAWINGS[i], baud, after=r.silence())
        got = r.b.drain(1, 43, wait=r.port.long)
        said = got[42] & 15 if len(got) == 43 and got[42] >> 4 == 0x800 else None
        ok = said == min(i, 10) and got[2:42] == list(b"hi chip " + DRAWINGS[i]) and \
            verdict(*got[:2]) == ("uart", wire, baud, False)
        r.log("digits", DRAWN[i], "at", baud, "on wire", wire, "said", said, "right" if ok else "wrong", got[:2])
        score.add("drawings", ok)
        if not ok:
            r.miss(got)
        r.lamps(15 if said is None else said)
    return score.end()


# ---------------------------------------------------------------- an eye outside our fpga

def read_uart(seen, g, baud):
    """bytes on one pin, and its measured bit time"""
    edges = [(t, v >> g & 1) for t, v in seen]
    moves = [e for i, e in enumerate(edges) if i == 0 or e[1] != edges[i - 1][1]]
    out, i, bit = [], 1, 1 / baud
    spans = []

    def level(t):
        now = 1
        for at, v in moves:
            if at > t:
                break
            now = v
        return now

    while i < len(moves):
        t, v = moves[i]
        if v:
            i += 1
            continue
        out.append(sum(level(t + (1.5 + k) * bit) << k for k in range(8)))
        inside = [m for m in moves[i:] if m[0] < t + 9.5 * bit]
        last = inside[-1][0]
        spans.append((last - t) / max(1, round((last - t) / bit)))
        while i < len(moves) and moves[i][0] < t + 9.5 * bit:
            i += 1
    return bytes(out), sum(spans) / len(spans) if spans else 0


def read_spi(seen, cs, sck, mosi):
    out, bits, was = [], [], None
    for _, v in seen:
        now = 0 if cs is None else v >> cs & 1, v >> sck & 1        # one frame needs no select wire
        if now[0]:
            bits = []
        elif was and was == (0, 0) and now[1]:
            bits.append(v >> mosi & 1)
            if len(bits) == 8:
                out.append(int("".join(map(str, bits)), 2))
                bits = []
        was = now
    return bytes(out)


@check("capture", "Raspberry Pi keeps each edge on wires of our chip, and this script decodes 32 serial bytes, with a bit time within 1%, and 16 SPI bytes", pi=True)
def capture(r):
    b, pi, eyes = r.b, r.pi, r.pi.eyes
    tx, cs, mosi, sck = [eyes[k] for k in ("tx", "cs", "mosi", "sck")]
    baud = eyes["baud"]
    r.fresh()
    pi.free()
    b.show(r.of_pi(tx), "uo0")
    r.begin(r.build("uart_tx", BIT=r.bit(baud)))
    data = r.bytes(r.few(32, 16))

    def send():
        for i in range(0, len(data), 16):
            b.push(0, data[i:i + 16])
            r.port.sleep(200 / baud)

    seen = pi.watch(send)
    got, bit = read_uart(seen, tx, baud)
    r.log("capture", getattr(pi, "sampled", "simulated"), "changes", len(seen), "sent", data.hex(), "decoded", got.hex(),
          "bit us", bit * 1e6)
    r.log("capture serial us and level", *[f"{(t - seen[0][0]) * 1e6:.1f} {v >> tx & 1}" for t, v in seen])
    need(got == data, "serial bytes differ")
    need(0.99 < bit * baud < 1.01, f"a bit takes {bit * 1e6:.3f} us")
    r.fresh()
    for g, wire in ((cs, "uio0"), (mosi, "uio1"), (sck, "uio3")):
        if g is not None:
            b.show(r.of_pi(g), wire)
    r.begin(r.build("spi_ctrl", HALF=eyes["half"]))
    frame = r.bytes(16)
    seen = pi.watch(lambda: r.spi(frame))
    heard = read_spi(seen, cs, sck, mosi)
    r.log("capture spi changes", len(seen), "sent", frame.hex(), "decoded", heard.hex())
    r.log("capture spi us, clock and data", *[f"{(t - seen[0][0]) * 1e6:.1f} {v >> sck & 1}{v >> mosi & 1}" for t, v in seen])
    need(heard == frame, "SPI bytes differ")
    return f"{len(got) + len(heard)} bytes decoded, a serial bit takes {bit * 1e6:.3f} us"


# ---------------------------------------------------------------- drivers of a stock linux kernel, last since each takes pins

def root(r, *words, data=None):
    """a command as root, gives its output, or None if it failed"""
    code, text = look.tool(words, root=True, data=data)
    r.log("root", *words, "gave", code, text[:200])
    return text if code == 0 else None


def overlay(r, words):
    """loads an overlay of this system, false if there is none of this name"""
    code, text = r.pi.overlay(words)
    r.log("overlay", words, "gave", code, text[:200])
    return code == 0


def soon(r, pattern, seconds):
    """a file, once it is there"""
    end = r.port.now() + seconds
    while r.port.now() < end:
        if glob.glob(pattern):
            return glob.glob(pattern)[0]
        r.port.sleep(0.2)
    return None


@check("linux-eeprom", "stock Linux driver at24 takes i2c_eeprom for a 24c02, and writes and reads 32 random bytes with none wrong", pi=True, real=True)
def linux_eeprom(r):
    bus, data = f"/sys/bus/i2c/devices/i2c-{r.pi.bus}", r.bytes(32)
    r.pi.enable()
    r.fresh()
    r.begin(r.build("i2c_eeprom", BUSY=2))
    join_i2c(r)
    if root(r, "modprobe", "at24") is None:
        raise Skip("this kernel has no at24")
    root(r, "sh", "-c", f"echo 24c02 0x50 > {bus}/new_device")
    try:
        path = soon(r, f"/sys/bus/i2c/devices/{r.pi.bus}-0050/eeprom", 3)
        need(path, "at24 found no part")
        need(root(r, "dd", f"of={path}", "bs=32", "seek=2", data=data) is not None, "at24 could not write")
        r.b.record()
        got = root(r, "cat", path)
        short = r.pulses(2, 3)
    finally:
        root(r, "sh", "-c", f"echo 0x50 > {bus}/delete_device")
    r.log("at24 sent", data.hex(), "got", got and got[64:96].hex())
    need(got and len(got) == 256 and got[64:96] == data, "bytes differ")
    return f"32 bytes equal, {short} pulses of at most 50 ns had no effect"


@check("linux-1wire", "stock Linux driver w1_therm finds ds18b20 by its number and reads 21.5 degrees", pi=True, real=True)
def linux_onewire(r):
    g = r.pi.one
    r.of_pi(g)
    r.fresh()
    r.pi.free()
    r.pi.release()
    r.b.polynomial(1, 0x8C)
    prog = r.build("ds18b20")
    prog.data.update({0: 0xE728, 1: 0xC5D6, 2: 0x00B4, 3: 0, 4: 0x0158})      # 28 and b4c5d6e7, 21.5 degrees
    rom = [v >> s & 255 for v in (prog.data[i] for i in range(4)) for s in (0, 8)]
    crc = 0
    for v in rom[:7]:
        crc ^= v
        for _ in range(8):
            crc = crc >> 1 ^ (0x8C if crc & 1 else 0)
    prog.data[3] = crc << 8 | rom[6]
    r.b.join("uio0", r.of_pi(g))
    r.begin(prog)
    if not overlay(r, f"w1-gpio gpiopin={g}"):
        raise Skip("this system has no w1-gpio overlay")
    try:
        root(r, "modprobe", "w1-therm")
        r.pi.pull(g)
        path = soon(r, "/sys/bus/w1/devices/28-*/temperature", 25)
        need(path, "w1_therm found no part")
        got, short = [], 0
        for _ in range(3):
            r.b.record()
            got.append(root(r, "cat", path))
            short += r.pulses(0)
    finally:
        r.pi.remove(f"w1-gpio gpiopin={g}")
    need("0000b4c5d6e7" in path, f"number in {path}")
    need([g and g.strip() for g in got] == [b"21500"] * 3, f"read {got}")
    return f"{path.split('/')[5]}, 21.5 degrees 3 times, {short} pulses of at most 50 ns had no effect"


@check("linux-dht", "stock Linux driver dht11 reads 21.5 degrees and 45.3 percent from dht22_sensor within 10 tries, and never another value", pi=True, real=True)
def linux_dht(r):
    g = r.pi.one
    r.of_pi(g)
    r.fresh()
    r.pi.free()
    r.pi.release()
    prog = r.build("dht22_sensor")
    prog.data.update({0: 453, 1: 215})
    r.b.join("uio0", r.of_pi(g))
    r.begin(prog)
    if not overlay(r, f"dht11 gpiopin={g}"):
        raise Skip("this system has no dht11 overlay")
    got = []
    try:
        r.pi.pull(g)
        path = soon(r, "/sys/bus/iio/devices/iio:device*/in_temp_input", 3)
        need(path, "no dht11 device")
        for _ in range(10):
            pair = [root(r, "cat", p) for p in (path, path.replace("temp", "humidityrelative"))]
            if all(pair):
                got.append(tuple(int(v) for v in pair))
                break
            r.port.sleep(2.1)
    finally:
        r.pi.remove(f"dht11 gpiopin={g}")
    need(got == [(21500, 45300)], f"read {got}")
    return "21.5 degrees, 45.3 percent"


REMOTES = {"nec": "nec", "rc5": "rc-5", "rc6": "rc-6", "sirc": "sony"}      # our names and those of linux
SCANCODE = "=QHHIQ"         # struct lirc_scancode of linux/lirc.h, time, flags, protocol, key and code
SEND_MODE, HEAR_MODE, SCANCODES = 0x40046911, 0x40046912, 8


def remote(rnd, kind, toggle):
    """a random code of a remote, as words of our programs, then as protocol and code of linux"""
    low, high = rnd.randrange(256), rnd.randrange(256)
    if kind == "nec":
        if rnd.random() < 0.5:
            return [low, high], 9, high << 8 | low
        a = rnd.choice([a for a in range(1, 256) if a ^ high != 255])       # a second address byte, no inverse of a first
        return [low, a << 8 | high], 10, high << 16 | a << 8 | low
    if kind == "rc5":
        a, c = high & 31, low & 127
        return [(c < 64) << 12 | toggle << 11 | a << 6 | c & 63], 2, a << 8 | c
    if kind == "rc6":
        return [toggle, high << 8 | low], 15, high << 8 | low
    n, proto = rnd.choice([(12, 6), (15, 7), (20, 8)])
    v = rnd.getrandbits(n)
    part = v >> 7 & 31, v >> 12
    a, b = part if n == 20 else (v >> 7, 0)
    return [n, v & 0xFFFF] + [v >> 16] * (n > 16), proto, a << 16 | b << 8 | v & 127


def lirc(r, driver):
    """folder and device file of an infrared driver, once both are there"""
    end = r.port.now() + 5
    while r.port.now() < end:
        for path in glob.glob("/sys/class/rc/rc*/lirc*"):
            with open(os.path.join(os.path.dirname(path), "uevent")) as f:
                if f"DRV_NAME={driver}" in f.read():
                    file = "/dev/" + os.path.basename(path)
                    r.pi.open_up([file])
                    return os.path.dirname(path), file
        r.port.sleep(0.2)
    raise Fail(f"no lirc device of {driver}")


def scancodes(fd, wait):
    """protocol, code and toggle of each remote which linux heard"""
    out = []
    while select.select([fd], [], [], wait)[0]:
        raw, wait = os.read(fd, 16 * 24), 0.05
        for _, flags, proto, _, code in struct.iter_unpack(SCANCODE, raw):
            out.append((proto, code, flags & 1))
    return out


@check("linux-remote", "Linux names 40 random codes of four remotes which our chip plays, NEC, RC5, RC6 and Sony, and our four receivers at once name 40 random codes which its driver gpio-ir-tx sends, none wrong and none twice", pi=True, real=True, limit=150)
def linux_remote(r):
    g, kinds, progs, at = r.pi.one, list(REMOTES), [], 0
    pin = r.of_pi(g)
    r.fresh()
    r.pi.free()
    r.pi.release()
    for i, k in enumerate(["ir_part", *(k + "_tx" for k in kinds), *(k + "_rx" for k in kinds)]):
        q = (i - 1) % 4
        text = asset(f"programs/{k}.s").decode()
        swap = [(f"pull {v}, 0", f"pull {v}, {q}") for v in "xyz" if f"pull {v}, 0" in text] + [("net0", f"net{q}")]
        progs.append(r.build(k, at, swap if "_tx" in k else [("push 1,", f"push {4 + q},"), ("ui0", "uio0")] if "_rx" in k else []))
        at += len(progs[-1].code)
    score, extra = Score(), 0

    def ours():
        """words which each of our receivers has"""
        return [[w for w in r.b.pull(4 + q, 4) if w is not None] for q in range(4)]

    # our lamp goes over one inside wire to our receiver part, whose output is on a real wire
    r.b.show(28, "uo0")
    r.b.hear("ui0", 28)
    r.b.join("uio0", pin)
    r.begin(*progs)
    if not overlay(r, f"gpio-ir gpio_pin={g}"):
        raise Skip("this system has no gpio-ir overlay")
    try:
        folder, path = lirc(r, "gpio_ir_recv")
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(fd, HEAR_MODE, struct.pack("I", SCANCODES))
            for q, k in enumerate(kinds):
                need(root(r, "sh", "-c", f"echo {REMOTES[k]} > {folder}/protocols") is not None, f"no decoder for {k}")
                scancodes(fd, 0.2)
                ours()
                for n in range(10):
                    words, proto, code = remote(r.rnd, k, n & 1)
                    r.b.push(q, words)
                    heard = scancodes(fd, 1)
                    mine = ours()
                    r.log("remote", k, words, "linux heard", heard, "wanted", (proto, code), "our own receivers", mine)
                    score.add(f"Linux heard {k}", heard == [(proto, code, n & 1 if k in ("rc5", "rc6") else 0)])
                    score.add("we heard ourselves", mine == [words if i == q else [] for i in range(4)])
                    r.port.sleep(0.05)
        finally:
            os.close(fd)
    finally:
        r.pi.remove(f"gpio-ir gpio_pin={g}")
    # now a pin of linux is a lamp, and our receiver part answers inside this fpga
    r.b.show(pin, "off")
    r.b.hear("ui0", pin)
    r.b.join("uio0", 29)
    if not overlay(r, f"gpio-ir-tx gpio_pin={g}"):
        raise Skip("this system has no gpio-ir-tx overlay")
    try:
        _, path = lirc(r, "gpio-ir-tx")
        fd = os.open(path, os.O_RDWR)
        try:
            fcntl.ioctl(fd, SEND_MODE, struct.pack("I", SCANCODES))
            r.port.sleep(0.2)
            ours()
            turns = kinds * 10
            r.rnd.shuffle(turns)
            for k in turns:
                words, proto, code = remote(r.rnd, k, 0)
                os.write(fd, struct.pack(SCANCODE, 0, 0, proto, 0, code))
                r.port.sleep(0.03)
                mine = ours()
                r.log("remote", k, (proto, code), "from linux, our receivers have", mine, "wanted", words)
                score.add(f"we heard {k}", mine == [words if i == k else [] for i in kinds])
        finally:
            os.close(fd)
    finally:
        r.pi.remove(f"gpio-ir-tx gpio_pin={g}")
    return score.end() + f", {at} instructions"


@check("linux-lights", "Linux sends 10 random pictures for 5 lights by its driver ws2812-pio, and ws2812_rx hears each byte", pi=True, real=True)
def linux_lights(r):
    g, words = r.pi.one, r.pi.lights
    pin = r.of_pi(g)
    r.fresh()
    r.pi.free()
    r.pi.release()
    r.b.hear("ui0", pin)
    r.begin(r.build("ws2812_rx"))
    if not overlay(r, words):
        raise Skip("this system has no ws2812-pio overlay")
    score = Score()
    try:
        path = soon(r, "/dev/leds[0-9]", 3)
        if not path:
            raise Skip("this computer's firmware gives no lights")
        root(r, "dd", f"of={path}", "bs=1", data=b"\0")         # brightness 0 keeps each byte as it is
        r.b.drain(1, 1000, 0.3)     # this driver darkens all lights as it loads, and once more after a new brightness
        for _ in range(10):
            lights = [r.bytes(3) for _ in range(5)]
            root(r, "dd", f"of={path}", "bs=20", data=b"".join(red_green_blue + b"\0" for red_green_blue in lights))
            want = [v for red, green, blue in lights for v in (green, red, blue)] + [0x8000 + 15]
            got = r.b.drain(1, len(want) + 1, 0.1)      # one word more, since none may follow
            r.log("lights", *[v.hex() for v in lights], "came as", got)
            score.add("pictures", got == want)
    finally:
        r.pi.remove(words)
    return score.end()


EVENT = struct.Struct("@llHHi")         # of linux, 16 bytes for a program of 32 bits and 24 for one of 64


@check("linux-knob", "Linux counts each step of 10 random turns both ways of a knob which encoder plays, by its driver rotary-encoder", pi=True, real=True)
def linux_knob(r):
    a, b = r.pi.knob
    pins = r.of_pi(a), r.of_pi(b)
    r.fresh()
    r.pi.free()
    r.pi.release()
    for pin, wire in zip(pins, ("uo0", "uo1")):
        r.b.show(pin, wire)
    r.begin(r.build("encoder", EDGE=r.b.khz))       # an edge each ms
    # linux counts up while its pin b moves first
    words = f"rotary-encoder pin_a={b} pin_b={a} relative_axis=1 steps-per-period=4"
    if not overlay(r, words):
        raise Skip("this system has no rotary-encoder overlay")
    score = Score()
    try:
        end, path = r.port.now() + 3, None
        while not path and r.port.now() < end:
            for f in glob.glob("/sys/class/input/input*/name"):
                with open(f) as text:
                    if "rotary" in text.read():
                        path = next(iter(glob.glob(os.path.dirname(f) + "/event*")), None)
            r.port.sleep(0.2)
        need(path, "no knob in /sys/class/input")
        path = "/dev/input/" + os.path.basename(path)
        r.pi.open_up([path])
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            for _ in range(10):
                steps = r.rnd.choice([-1, 1]) * r.rnd.randint(1, 60)
                r.b.push(0, [steps])
                moved, end = 0, r.port.now() + 0.2
                while r.port.now() < end:
                    if select.select([fd], [], [], 0.02)[0]:
                        moved += sum(v for _, _, kind, _, v in EVENT.iter_unpack(os.read(fd, 64 * EVENT.size)) if kind == 2)
                r.log("knob", steps, "linux counted", moved)
                score.add("turns", moved == steps)
        finally:
            os.close(fd)
    finally:
        r.pi.remove(words)
    return score.end()


# ---------------------------------------------------------------- our larger blind test

@check("lottery", "nine gives equal names, wires, rates and words on this board and in simulation, for as many of 8,640 hidden devices as --minutes allows, with as many of each protocol, and an answer may only differ if both real pins move at once, since then an edge may come a clock sooner or later", limit=180)
def hidden(r):
    play, said, whole = devices(r)
    need(whole and play.total("different") == play.total("crowded"), said)
    return said


@check("lottery-inside", "nine gives equal names, wires, rates and words on this board and in simulation, for as many of 8,640 hidden devices as --minutes allows, with all four wires inside its FPGA", limit=180)
def hidden_inside(r):
    play, said, whole = devices(r, lottery.INSIDE)
    need(whole and not play.total("different"), said)
    return said


def devices(r, pins=None):
    """plays hidden devices on two real pins and two inside, or on these, and gives all counts, a text, and whether all went well"""
    if r.board["name"] != "acorn" or r.b.khz != 60000:
        raise Skip("needs our chip at 60 MHz behind a serial line at 1 Mbaud, as on an Acorn")
    if not r.minutes:
        raise Skip("--minutes is 0")
    rows = lottery.rows(asset("lottery.csv").decode())
    turns = lottery.turns(rows, r.rnd) if r.real else lottery.short(rows, 3 if os.environ.get("LONG") else 1)
    play, begin, told, others, early = lottery.Play(r, r.build("nine"), r.few(475, 8), LAMPS, pins), r.port.now(), 1, 0, ""
    cases = lottery.prepared([w for turn in turns for w in turn], (os.cpu_count() or 2) - 1 if r.real else 0)
    try:
        for turn in turns:
            minutes = (r.port.now() - begin) / 60
            if r.real and minutes > r.minutes:
                break
            if minutes > told:
                told += 1
                print(f"lottery, {play.total('equal'):,} of {play.total('devices'):,} answers equal", flush=True)
                r.alone()
            for case in (c for _ in turn for c in next(cases)):
                if case.sum == case.row["input"]:
                    play.send(case)
                else:           # never plays levels which our simulation has not seen
                    others += 1
                    r.log(*(case.row[k] for k in lottery.KEY), case.sum, "not played, our simulation had levels", case.row["input"])
        play.end()
        minutes = (r.port.now() - begin) / 60
        late = play.safe(play.measure)
    except line.Lost as e:
        minutes, late, early = (r.port.now() - begin) / 60, play.late, f", ended early, {e}"
    finally:
        cases.close()
    text = lottery.lines(play.table())
    r.log("lottery took", round(minutes, 2), "minutes, serial line lost bytes", play.torn, "times")
    for what in ("pads", "changes", "time"):
        r.log("lottery", what, {k: n for (first, k), n in play.count.items() if first == what})
    for row in text:
        r.log(row)
    print("\n".join(text), flush=True)
    n, equal = play.total("devices"), play.total("equal")
    said = f"{equal:,} of {n:,} answers equal, {play.total('right'):,} right, {play.total('no name'):,} without a name, " \
        f"{play.total('wrong'):,} wrong, {n / minutes:,.0f} a minute, pins {play.late}" + f" and {late} at an end" * (late != play.late) \
        + f", {play.total('crowded')} of {n - equal} different ones where both real pins move at once" * (n > equal and not pins) \
        + f", {others} not played since levels differ" * bool(others) + early
    return play, said, n and not others and not early


# ---------------------------------------------------------------- two of our chips

@check("pair", "two of our chips inside one FPGA, each on a clock of its own, speak 1,000 protocols drawn by a public lottery, one as a controller and one as a device, each protocol works in 4 of 4 exchanges with all words right on both sides and all levels as its description has these, or is stopped by our compiler, as foretold in pair.csv, and no wire is driven apart, then with --draw 1,000 more of a later round, which no simulation has played, and none of these is wrong", limit=180)
def mates(r):
    if r.board["name"] != "pair":
        raise Skip("needs two of our chips, and this board holds one")
    if not r.minutes:
        raise Skip("--minutes is 0")
    r.held.clear()
    both, source, begin, told, early = pair.Both(r.b, r.log), asset("invented/draw.py"), r.port.now(), 1, ""
    plays = [pair.Play(r, both, source, pair.SEED, pair.rows(asset("pair.csv").decode()))]
    if r.draw:
        plays.append(pair.Play(r, both, source, r.draw))
        print("new draw from", r.draw, flush=True)          # a wrong digit makes another draw, so a person can compare these now
        if not r.real and os.environ.get("NEW"):
            del plays[0]        # after a board has played a new draw, a simulation plays this one alone

    def played():
        return ", ".join(f"{p.name} {p.total('drawn'):,} of {len(p.numbers):,} played, {p.total('works'):,} work, "
                         f"{p.count['damaged']:,} damaged messages" for p in plays)

    def over():
        """true once --minutes are over, and once a minute a line for whoever reads along"""
        nonlocal told
        minutes = (r.port.now() - begin) / 60
        if r.real and minutes > told:
            told += 1
            r.log("until now", played())
            print("pair,", played(), flush=True)
            r.alone()
        return r.real and minutes > r.minutes

    first, second = both.safe(lambda: both.clocks(r.few(500, 4)))
    mhz, off = r.b.khz / 1000 * second / first, abs(second - first * pair.KHZ[1] / pair.KHZ[0])     # this one in clocks
    r.log("our second chip counts", second, "clocks while our first one counts", first, "which makes", mhz, "MHz")
    try:
        for play in plays:
            start = r.port.now()
            for n in play.numbers:
                if over():
                    early = f", time was over, add --minutes {2 * r.minutes:g}"
                    break
                play.play(n)
            play.log("these protocols took", round(r.port.now() - start, 2), "s")
            play.again()
            if play.old:
                play.show(pair.SHOWN)
        rest = [(play, n) for play in plays for n in play.numbers]
        for play, n in r.rnd.sample(rest, len(rest)):
            if early or over():
                break
            play.harm(n)
    except line.Lost as e:
        early = f", ended early, {e}"
    finally:
        r.log("pair took", round((r.port.now() - begin) / 60, 2), "minutes, serial line lost bytes", both.torn, "times,", played())
        rows = [[*lottery.lines(play.table()), *play.report()] for play in plays]
        for play, some in zip(plays, rows):
            for row in some:
                play.log(row)
        for play, some in zip(plays, rows):         # a terminal may be gone, so our log comes first
            print(play.name, *some, sep="\n", flush=True)
    r.b.free()
    said = ", ".join([*(p.said() if p.old else f"{p.name}, {p.said()}" for p in plays), f"clocks {r.b.khz / 1000:g} and {mhz:.3f} MHz"])
    wrong = f", second clock is off, {pair.KHZ[1] / 1000:.3f} MHz are right" if off > 3 else ""
    need(all(p.right() for p in plays) and not early and not wrong, said + wrong + early)
    return said


# ---------------------------------------------------------------- unknown languages

@check("learn", "our chip hears two strangers speak languages drawn by a public lottery, a program which gets words of its tape and nothing else writes each language down, and our chip then takes both sides with programs made from these lines alone, 90 of 100 languages work on both sides, none breaks our scripts, and each changed copy of learned lines fails", limit=180)
def learn(r):
    if r.board["name"] not in ("acorn", "pair") or r.b.khz != 60000:
        raise Skip("needs our chip at 60 MHz behind a serial line at 1 Mbaud, and pins which end inside its FPGA, as on an Acorn")
    if not r.minutes:
        raise Skip("--minutes is 0")
    r.held.clear()
    begin, told = r.port.now(), 1

    def over():
        """true once --minutes are over, and once a minute a line for whoever reads along"""
        nonlocal told
        minutes = (r.port.now() - begin) / 60
        if r.real and minutes > told:
            told += 1
            print("learn,", play.said(), flush=True)
            r.alone()
        return r.real and minutes > r.minutes

    with tempfile.TemporaryDirectory(prefix="ears") as folder:
        root = ears.unpacked(asset, folder) if os.path.isfile(HERE) else os.path.join(HERE, "..")
        play = ears.Play(r, root, dict(os.environ, PYTHONPYCACHEPREFIX=os.path.join(folder, "cache")), ears.program(asset))
        r.log("languages drawn from", play.seed)
        try:
            play.play(over)
        except line.Lost as e:
            r.log("ended early,", e)
            need(False, f"ended early, {e}, {play.said()}")
        finally:
            play.close()
            for row in play.table():
                r.log(row)
            r.log("learn took", round((r.port.now() - begin) / 60, 2), "minutes, serial line lost bytes", play.ears.torn,
                  "times, parts played once more", play.ears.lost)
        print(*play.table(), sep="\n", flush=True)
    r.b.free()
    n = len(play.rows)
    need(n and play.count("learned") >= 0.9 * n and not play.count("broken") and not play.missed(), play.said())
    return play.said()


# ---------------------------------------------------------------- programs which need each clock

@check("tight", "our chip takes each side of a protocol at 400,000 bits/s or more for which our compiler has no simpler program than a tight one, against our player over wires inside this FPGA, while our host reads memory, each level change comes in time, each word is right and none is missing, and one program of ten plays twice more, against a player with one wrong detail, which has to fail, and beside eight more threads, which tells whether it needs our chip for itself", limit=60)
def quick(r):
    if r.board["name"] not in ("acorn", "pair") or r.b.khz != 60000:
        raise Skip("needs our chip at 60 MHz behind a serial line at 1 Mbaud, and pins which end inside its FPGA, as on an Acorn")
    if not r.minutes:
        raise Skip("--minutes is 0")
    r.held.clear()
    begin, told = r.port.now(), 1

    def over():
        """true once --minutes are over, and once a minute a line for whoever reads along"""
        nonlocal told
        minutes = (r.port.now() - begin) / 60
        if r.real and minutes > told:
            told += 1
            print("tight,", play.said(), flush=True)
            r.alone()
        return r.real and minutes > r.minutes

    with tempfile.TemporaryDirectory(prefix="tight") as folder:
        root = ears.unpacked(asset, folder) if os.path.isfile(HERE) else os.path.join(HERE, "..")
        play = tight.Play(r, root, dict(os.environ, PYTHONPYCACHEPREFIX=os.path.join(folder, "cache")), tight.rows(asset("tight.csv").decode()))
        need(play.todo, "none of these numbers has a tight program")
        try:
            play.play(over)
        except line.Lost as e:
            r.log("ended early,", e)
            need(False, f"ended early, {e}, {play.said()}")
        finally:
            play.close()
            for row in play.table():
                r.log(row)
            r.log("tight took", round((r.port.now() - begin) / 60, 2), "minutes, serial line lost bytes", play.wires.torn, "times")
        print(*play.table(), sep="\n", flush=True)
    r.b.free()
    need(play.right(), play.said())
    return play.said()
