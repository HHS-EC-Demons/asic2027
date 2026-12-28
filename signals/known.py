# SPDX-License-Identifier: Apache-2.0
"""plays recordings to programs which know their protocol, wires and rate, and counts where ours hear all words of sigrok

python3 signals/known.py dumps sigrok-test --theirs results.json --part 1/4 --out known1.csv
python3 signals/known.py --table known*.csv --theirs results.json
"""

import argparse
import collections
import concurrent.futures
import csv
import dataclasses
import datetime
import json
import os
import pathlib
import re
import sys
import traceback

import numpy

import choose
import judge
import readers
import records
import replay
from replay import CLK, asm

CRC15 = [[0xA0, 2, 0x4CD1, 0]]
CLOCKS = choose.CLOCKS | {"signature": "clk", "xy2-100": "clk"}
LONGER = {"dcf77": 1000}            # times as many seconds of a recording as others get
WORDS = "signals/deep.s", "signals/deep_words.s"
BYTES = "signals/deep.s", "signals/deep_bytes.s"
DARK = 10e-3                        # seconds a remote is quiet before a recording, as ours need 3 ms of dark before a message
FIELDS = "path decoder program group slow messages missing wrong extra early seconds clocks sample_ns clock_mhz together note".split()


@dataclasses.dataclass
class Play:
    """a program, a wire or a level for each pad, what sigrok hears, and how to read words of queue 1 in same form"""
    program: str
    pads: dict
    want: list
    read: object
    defs: dict = dataclasses.field(default_factory=dict)
    edits: tuple = ()
    frames: list = dataclasses.field(default_factory=list)
    dark: float = 0
    more: tuple = ()                # files with more threads
    speed: int = 1


def number(text):
    """a number at an end of a text, in hex after 0x"""
    return int(text.split("0x")[-1], 16) if "0x" in text else int(re.findall(r"\d+", text)[0])


def heard(case, levels, rate, at, shown, **more):
    """what a sigrok decoder with options of this case says, only these classes"""
    name = case.decoder
    return judge.sigrok(levels, rate, judge.called(name, at, case.options | more), f"{name}={shown}")


def uart(case, levels, rate, at):
    o = case.options
    bits, parity = int(o.get("data_bits", 8)), o.get("parity", "none")
    keep = {k: v for k, v in o.items() if k in ("baudrate", "data_bits", "parity", "stop_bits")}
    kind = {"none": 1, "ignore": 1, "zero": 4, "one": 5, "even": 6, "odd": 7}[parity]
    for role, wire in at.items():
        turned = o.get(f"invert_{role}") == "yes"
        call = judge.called("uart", {"rx": wire}, {**keep, "invert_rx": "yes" if turned else "no", "format": "hex"})
        want = [int(t, 16) for _, t in judge.sigrok(levels, rate, call, "uart=rx-data")]
        yield Play("programs/uart_any_rx.s", {"ui0": role}, want,
                   lambda words: [0 if w == 0xA000 else w & (1 << bits) - 1 for w in words],
                   {"BIT": round(CLK / case.bits()), "BITS": bits, "PAR": kind},
                   (("mode lsb", "mode lsb inv_in inv_ck"),) if turned else ())


def i2c(case, levels, rate, at):
    want = judge.i2c(levels, rate, at, {})[0]["sda"]
    yield Play("signals/i2c_tap.s", {"uio0": "scl", "uio1": "sda"}, want, lambda words: [w >> 15 << 9 | w & 0x1FF for w in words])


def spi(case, levels, rate, at):
    def read(words):
        out, words = [], iter(words)
        for n in words:
            for left in range(n, 0, -2):
                w = next(words, 0)
                out += [w >> 8, w & 255] if left > 1 else [w]
        return out
    o = case.options
    turned = o.get("cpol", "0") != o.get("cpha", "0")
    program, words = "signals/spi_tap.s", {"tape0 high": "tape0 low", "do 1 { fall: }": "do 1 { rise: }"}
    if quality(case, levels, rate, at).get("clock_mhz", 0) > 5:         # too fast for our tape
        program, words = "signals/spi_fast_tap.s", {"uio0 high": "uio0 low", "bset q, 0, high": "bclr q, 0, high"}
    edits = tuple(words.items()) if o.get("cs_polarity") == "active-high" else ()
    for role, want in judge.spi(levels, rate, at, o)[0].items():
        yield Play(program, {"uio0": "cs" if "cs" in at else 0, "uio1": "clk", "uio2": role}, want, read, {"EDGE": 2 * turned}, edits, more=BYTES)


def can(case, levels, rate, at):
    def read(words):
        out, words = [], collections.deque(words)
        while words:
            head = words.popleft()
            n = 1 + (head >> 5 & 1) + (0 if head & 16 else min(head & 15, 8))
            one = [words.popleft() for _ in range(min(n, len(words)))]
            if head & 32 and len(one) > 1:
                out.append(f"long id {one[0] << 16 | one[1]}")
            elif one:
                out.append(0x8000 | one[0])
            out += one[1 + (head >> 5 & 1):]
        return out
    yield Play("programs/can.s", {"ui0": "can_rx"}, judge.can(levels, rate, at, case.options)[0]["any"], read,
               {"BIT": round(CLK / case.bits())}, frames=CRC15)


def usb(case, levels, rate, at):
    yield Play("signals/usb_tap.s", {"uio0": "dp", "uio1": "dm"}, judge.usb(levels, rate, at, case.options)[0]["any"], readers.usb)


def ps2(case, levels, rate, at):
    yield Play("programs/ps2_host.s", {"uio2": "clk", "uio3": "data"}, judge.ps2(levels, rate, at, case.options)[0]["any"],
               lambda words: [w & 0xFF for w in words if w < 0x200])


def nec(case, levels, rate, at):
    want, now = [], {}
    wide = "yes" if "/extended/" in case.path else "no"
    for c, text in heard(case, levels, rate, at, "addr:cmd:cmd-inv:repeat-code", extended=wide):
        if c == "repeat-code":
            want.append("repeat")
        elif c == "cmd-inv":
            want.append("{addr:x} {cmd:x}".format(**now))
        else:
            now[c] = number(text)

    def read(words):
        out, words = [], iter(words)
        for w in words:
            out.append("repeat" if w == 0x100 else f"{next(words, 0):x} {w:x}")
        return out
    yield Play("programs/nec_rx.s", {"ui0": "ir"}, want, read, dark=DARK)


def rc5(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "togglebit-0:togglebit-1:address:command"):
        now[c[:9]] = number(text)
        if c == "command":
            want.append(f"{now['togglebit']} {now['address']} {now['command']}")
    yield Play("programs/rc5_rx.s", {"ui0": "ir"}, want, lambda words: [f"{w >> 11 & 1} {w >> 6 & 31} {w & 63}" for w in words], dark=DARK)


def rc6(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "field:togglebit:address:command"):
        now[c] = int(text.split()[-1], 16)
        if c == "command":
            want.append("{field} {togglebit} {address:x} {command:x}".format(**now))

    def read(words):
        out, words = [], iter(words)
        for head in words:
            a, b = next(words, 0), next(words, 0) if head >> 1 == 6 else None
            out.append(f"{head >> 1} {head & 1} " + (f"{a >> 8:x} {a & 255:x}" if b is None else f"{a:x} {b:x}"))
        return out
    yield Play("signals/rc6_tap.s", {"ui0": "ir"}, want, read, dark=DARK)


def sirc(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "command:address:extended:remote"):
        if c == "remote":
            want.append(" ".join(f"{now[k]:x}" for k in ("command", "address", "extended") if k in now))
            now = {}
        else:
            now[c] = number(text)

    def read(words):
        out, words = [], iter(words)
        for n in words:
            v = next(words, 0) | (next(words, 0) << 16 if n > 16 else 0)
            parts = [v & 127, v >> 7 & 31, v >> 12] if n == 20 else [v & 127, v >> 7]
            out.append(" ".join(f"{p:x}" for p in parts))
        return out
    yield Play("programs/sirc_rx.s", {"ui0": "ir"}, want, read, dark=DARK)


def em4100(case, levels, rate, at):
    want = [text.split()[-1] for _, text in heard(case, levels, rate, at, "tag")]

    def read(words):
        found = [words[i:i + 4] for i in range(len(words) - 3)]
        return [f"{a:02X}{b:04X}{c:04X}" for a, b, c, end in found if end == 0x100 and a < 256]
    high = case.options.get("polarity", "active-high") == "active-high"     # a 1 is high then low
    yield Play("signals/tag_tap.s", {"ui0": "data"}, want, read, {"BIT": 480 * int(case.options.get("datarate", 64))},
               (("mode inv_in", "mode"),) if high else ())


def caliper(case, levels, rate, at):
    want = [text for _, text in heard(case, levels, rate, at, "measurement", changes="no")]

    def read(words):
        out = []
        for v, more in zip(words[::2], words[1::2]):
            v = -v if more >> 4 & 1 else v
            out.append(f"{v / 2000}in" if more >> 7 & 1 else f"{v / 100}mm")
        return out
    yield Play("programs/caliper_rx.s", {"ui0": "clk", "ui1": "data"}, want, read)


def wiegand(case, levels, rate, at):
    want = [m[0] for _, text in heard(case, levels, rate, at, "state") for m in [re.match(r"\d+ bits [01]+", text)] if m]

    def read(words):
        out, bits = [], ""
        for w in words:
            if w & 0x100:
                out.append(f"{w & 0xFF} bits {bits}")
                bits = ""
            else:
                bits += str(w & 1)
        return out
    yield Play("signals/wiegand_tap.s", {"ui0": "d0", "ui1": "d1"}, want, read)


def miller(case, levels, rate, at):
    want = [text for _, text in heard(case, levels, rate, at, "bitstring") if set(text) <= {"0", "1"}]

    def read(words):
        out, now = [], ""
        for w in words:
            if w & 0x8000:
                out.append(now + "".join(str(w >> i & 1) for i in range(w >> 8 & 15)))
                now = ""
            else:
                odd = 1 ^ bin(w & 0xFF).count("1") & 1 ^ w >> 8 & 1
                now += "".join(str(w >> i & 1) for i in range(8)) + str(odd)
        return out
    yield Play("programs/miller_rx.s", {"ui0": "data"}, want, read)


def qi(case, levels, rate, at):
    want = [int(text, 16) for _, text in heard(case, levels, rate, at, "byte-data")]

    def read(words):
        out, check = [], 0
        for w in words:
            if w < 0x100:
                out.append(w)
                check ^= w
            else:
                out += [check] if w == 0x100 else []
                check = 0
        return out
    yield Play("programs/qi_charger.s", {"ui0": "qi"}, want, read)


def dsi(case, levels, rate, at):
    want = [int(text.split()[-1], 16) for _, text in heard(case, levels, rate, at, "raw") if text.startswith("Data")]
    yield Play("programs/dsi_gear.s", {"ui0": "dsi"}, want, lambda words: [w & 0xFF for w in words])


def swd(case, levels, rate, at):
    want = []
    for c, text in heard(case, levels, rate, at, "ack:data"):
        if c == "ack":
            want.append(text)
        elif want[-1:] == ["OK"]:       # data after a wait or a fault means nothing
            want.append(text)

    def read(words):
        out, words = [], iter(words)
        for answer in words:
            out.append({4: "OK", 2: "WAIT", 1: "FAULT", 7: "NOREPLY"}.get(answer, "ERROR"))
            if answer == 4:
                low = next(words, 0)
                out.append(f"0x{next(words, 0) << 16 | low:08x}")
        return out
    yield Play("signals/swd_tap.s", {"uio0": "swclk", "uio1": "swdio"}, want, read, more=WORDS)


def jtag(case, levels, rate, at):
    scans = [re.match(r"([DI]R) TD[IO]: ([01]*) ", text).groups() for _, text in heard(case, levels, rate, at, "bitstring-tdi:bitstring-tdo")]
    want = [f"{kind} {tdi} {tdo}" for (kind, tdi), (_, tdo) in zip(scans[::2], scans[1::2])]

    def read(words):
        out, bits = [], ["", ""]
        for head, *pair in zip(words[::3], words[1::3], words[2::3]):
            for i, w in enumerate(pair):
                bits[i] += format(w, f"0{head & 255}b") if head & 255 else ""
            if head & 0x200:
                out.append(" ".join(["IR" if head & 0x100 else "DR"] + [b[::-1] for b in bits]))
                bits = ["", ""]
        return out
    yield Play("signals/jtag_tap.s", {"uio0": "tck", "uio1": "tms", "uio2": "tdi", "uio3": "tdo"}, want, read, more=WORDS)


def am230x(case, levels, rate, at):
    want = [int(text.split()[-1], 16) for _, text in heard(case, levels, rate, at, "byte")]
    yield Play("signals/dht_tap.s", {"uio0": "sda"}, want, list)


def onewire(case, levels, rate, at):
    want = [int(text[-1]) if c == "bit" else 2 if c == "reset" else 4 if "false" in text else 3
            for c, text in heard(case, levels, rate, at, "bit:reset:presence")]
    yield Play("signals/onewire_tap.s", {"uio0": "owr"}, want, list)


def mdio(case, levels, rate, at):
    want, now = [], {}
    for _, text in heard(case, levels, rate, at, "frame"):
        name, _, value = text.partition(": ")
        now[name.split()[0]] = value or text
        if name == "DATA":
            want.append(" ".join([now["ST"][11:13], now["OP"], *(now[a] for a in ("PHYAD", "PRTAD", "REGAD", "DEVAD") if a in now), value]))
            now = {}

    def read(words):
        out = []
        for a, data in zip(words[::2], words[1::2]):
            wide, op = not a >> 14, a >> 12 & 3
            name = ("ADDR", "WRITE", "READINC", "READ")[op] if wide else "READ" if op >> 1 else "WRITE"
            out.append(f"{45 if wide else 22} {name} {a >> 7 & 31:02d} {a >> 2 & 31:02d} {data:04X}")
        return out
    yield Play("signals/mdio_tap.s", {"uio0": "mdc", "uio1": "mdio"}, want, read)


def cec(case, levels, rate, at):
    want = []
    for c, text in heard(case, levels, rate, at, "byte:eom-0:eom-1"):
        if c == "byte":
            want.append(int(text, 16))
        elif text == "EOM=Y" and want:
            want[-1] |= 0x100
    yield Play("signals/cec_tap.s", {"uio0": "cec"}, want, list)


def power(case, levels, rate, at):
    def read(words):
        out, text = [], []
        for w in words + [0x100]:
            if w & 0x100:
                if len(text) > 1:
                    head = text[0] | text[1] << 8
                    more = [int.from_bytes(bytes(text[i:i + 4]), "little") for i in range(2, 6 + 4 * (head >> 12 & 7), 4)]
                    out.append(" ".join([f"{head:04x}"] + [f"{v:08x}" for v in more]))
                text = []
            else:
                text.append(w)
        return out
    for role, wire in at.items():
        want = []
        for c, text in judge.sigrok(levels, rate, judge.called("usb_power_delivery", {"cc1": wire}, {}), "usb_power_delivery=header:data:crc"):
            if c == "header":
                want.append(text[2:])
            elif want:
                want[-1] += " " + re.split("[]:]", text)[-1]
        yield Play("signals/pd_tap.s", {"uio0": role}, want, read)


def leds(case, levels, rate, at):
    want, bits = [], ""
    for c, text in heard(case, levels, rate, at, "bit:reset"):
        bits = "" if c == "reset" else bits + text
        if len(bits) == 8:
            want.append(int(bits, 2))
            bits = ""
    yield Play("programs/ws2812_rx.s", {"ui0": "din"}, want, lambda words: [w for w in words if w < 0x100])


def crc8(data):
    """crc of a j1850 message"""
    c = 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = c << 1 & 0xFF ^ 0x1D * (c >> 7)
    return c ^ 0xFF


def j1850(case, levels, rate, at):
    want, now = [], []
    for c, text in heard(case, levels, rate, at, "byte:ifs"):
        if c == "byte":
            now.append(int(text, 16))
        else:                       # our program checks a last byte, which is a crc, and keeps this one
            want += now[:-2] + [0x100 | now[-2]] if len(now) > 1 and crc8(now[:-1]) == now[-1] else []
            now = []
    # a probe made each high pulse 32 us longer and left spikes, so two more threads clean this wire
    yield Play("programs/j1850.s", {"ui0": "data"}, want, list, frames=[[0xA0, 2, 0xB8, 0]], more=("signals/clean.s",),
               edits=(("        spawn send\n        wire in=ui0 ck=ui0\n", "        spawn clean\n        spawn shape\n        wire in=net1 ck=net1\n"),))


def dali(case, levels, rate, at):
    want = []
    for _, text in heard(case, levels, rate, at, "raw"):
        if text.startswith("Start"):
            want.append("")
        else:
            want[-1] += text[-2:]

    def read(words):
        return "".join(" " if w & 0x100 else f"{w:02X}" for w in words).split()
    yield Play("signals/dali_tap.s", {"uio0": "dali"}, want, read)


def exists(now):
    """true if a clock shows this time and a calendar has this day"""
    try:
        when = datetime.datetime(2000 + now["year"], now["month"], now["day"], now["hour"], now["minute"])
    except ValueError:
        return False
    return when.isoweekday() == now["day-of-week"]


def dcf77(case, levels, rate, at):
    """a minute takes 60 s, so this one plays 1000 times faster

    sigrok goes on counting after a gap or a false pulse, so a minute only counts with right checks and a time which exists
    """
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "start-of-minute:start-of-time:minute:minute-parity:hour:hour-parity:day:day-of-week:month:year:date-parity"):
        if c == "start-of-minute":
            now = {}
        now[c] = "OK" in text if c.endswith("parity") else True if c.startswith("start") else number(text)
        if c == "date-parity":
            if len(now) == 11 and all(now[k] for k in now if k.endswith("parity")) and exists(now):
                want.append("{hour:02}:{minute:02} {day}.{month}.{year}".format(**now))
            now = {}

    def read(words):
        out, words = [], iter(words)
        for w in words:
            if w != 0x8000:
                _, minute, hour, day, month = (next(words, 0) for _ in range(5))
                bcd = [(v >> 4) * 10 + (v & 15) for v in (hour, minute, day & 63, month & 31, month >> 5)]
                out.append("{:02}:{:02} {}.{}.{}".format(*bcd))
        return out
    yield Play("signals/dcf77_tap.s", {"ui0": "data"}, want, read, {"TICK": 30}, speed=1000)


def weather(case, levels, rate, at):
    call = judge.called("ook", at, case.options) + ",ook_oregon"
    want = []
    for _, text in judge.sigrok(levels, rate, call, "ook_oregon=field"):
        m = re.fullmatch(r"(?:(\w+): )?([0-9a-f]+)", text)
        if m and m[1] == "SensorID":
            want.append("")
        if m and want:
            want[-1] += m[2]

    def digits(bits):
        """digits after a start, as versions 2.1 and 3 of oregon scientific send these"""
        old, new = re.search("(?:^|01010101)10011001", bits), re.search("(?:^|11111111)0101", bits)
        bits = bits[old.end() + 1::2] if old else bits[new.end():] if new else ""       # an old sensor sends each bit after its inverse
        return "".join(f"{int(bits[i:i + 4][::-1], 2):x}" for i in range(0, len(bits) - 3, 4))

    def read(words):
        out, bits = [], ""
        for w in words:
            if w < 0x100:
                bits += f"{w:08b}"
                continue
            n = w >> 8 & 15
            said, bits = digits(bits + (f"{w & 255:0{n}b}" if n else "")), ""
            near = [t for t in want if abs(len(t) - len(said)) < 2 and (t.startswith(said) or said.startswith(t))]
            out += [near[0] if near else said] if len(said) > 8 else []     # either may hear one more digit in a last edge
        return out
    yield Play("signals/ook_tap.s", {"uio0": "data"}, want, read)


def pjdl(case, levels, rate, at):
    want = [re.sub(" (WAIT|SHORT).*", "", text).replace("INIT ", "").replace("SYNC ", "")
            for _, text in heard(case, levels, rate, at, "frame-bytes")]
    want = [text for text in want if re.fullmatch("[0-9a-f]{2}( [0-9a-f]{2})*", text)]     # some hold no byte

    def read(words):
        return "".join("," if w & 0x300 else f"{w:02x} " for w in words).replace(" ,", ",").strip(", ").split(",")
    # spikes of 0.25 us come between frames, so one more thread cleans this wire
    yield Play("programs/pjdl_rx.s", {"uio0": "data"}, want, read, frames=[[0xA0, 2, 0x97, 0]], more=("signals/clean.s",),
               edits=(("        bne z, ADDR, start\n", ""), ("        beq z, 0, start\n        mov q", "        jmp start\n        mov q"),
                      ("wire in=ui0 ck=ui0", "wire in=uio0 ck=uio0"), ("guard uio0 low", "guard net0 low"),
                      ("        wire in=uio0 ck=uio0 out=uio0\n", "        spawn clean\n        wire in=net0 ck=net0 out=uio0\n")))


def remote(case, levels, rate, at):
    want, bits = [], ""
    for c, text in heard(case, levels, rate, at, "bit-0:bit-1:bit-f:bit-u:bit-sync"):
        if text == "Sync":
            want += [bits[-12:]] if len(bits) >= 12 else []
            bits = ""
        else:
            bits += text

    def read(words):
        codes = [f"{a:08b}{b:016b}" for a, b in zip(words[::2], words[1::2])]
        codes = ["".join({"00": "0", "11": "1", "01": "f"}.get(c[i:i + 2], "U") for i in range(0, 24, 2)) for c in codes]
        out, k = [], 0
        for c in codes:             # sigrok gives U for a pulse outside its limits, so any digit of ours fits there
            n = next((n for n in range(k, len(want)) if all(a in ("U", b) for a, b in zip(want[n], c))), None)
            out.append(c if n is None else want[n])
            k = k if n is None else n + 1
        return out
    yield Play("signals/remote_tap.s", {"uio0": "data"}, want, read)


def stepper(case, levels, rate, at):
    want = [int(text.split()[0]) for _, text in heard(case, levels, rate, at, "position", unit="steps")]
    yield Play("signals/step_tap.s", {"uio0": "step", "uio1": "dir"}, want, lambda words: [w - (w >> 15 << 16) for w in words])


def xy2(case, levels, rate, at):
    want = [int(text) for _, text in heard(case, levels, rate, at, "position")]

    def read(words):
        frames = [a << 10 | b for a, b in zip(words[::2], words[1::2])]
        return [(f >> 1 & 0xFFFF) - (f >> 16 & 1) * 0x10000 for f in frames if f >> 17 == 1]
    yield Play("signals/xy2_tap.s", {"uio0": "clk", "uio1": "sync", "uio2": "data"}, want, read)


def flexray(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "id:header-crc:cycle:data-byte:frame-crc"):
        now[c] = now.get(c, "") + text.split(": ")[1].split()[0].removeprefix("0x").upper()
        if c == "frame-crc":
            want.append(" ".join(now.get(k, "") for k in ("id", "cycle", "data-byte", "header-crc", "frame-crc")))
            now = {}

    def read(words):
        out, bits = [], ""
        for w in words:
            bits += f"{w & 255:08b}"[::-1]
            if not w & 0x100:
                part = lambda a, b: int(bits[a:b] or "0", 2)
                data = "".join(f"{part(i, i + 8):02X}" for i in range(40, len(bits) - 24, 8))
                if len(bits) >= 64 and w < 0x200:
                    out.append(f"{part(5, 16)} {part(34, 40)} {data} {part(23, 34):X} {part(len(bits) - 24, len(bits)):X}")
                bits = ""
        return out
    yield Play("signals/flexray_tap.s", {"ui0": "channel"}, want, read, more=WORDS)


def i2s(case, levels, rate, at):
    said = heard(case, levels, rate, at, "left:right:warnings")
    want = [text[-8:] for c, text in said if c != "warnings"]
    if any(c == "warnings" for c, _ in said[:3]):           # a recording starts inside a word
        want = want[1:]
    yield Play("signals/i2s_tap.s", {"uio0": "sck", "uio1": "ws", "uio2": "sd"}, want,
               lambda words: [f"{a:04x}{b:04x}" for a, b in zip(words[::2], words[1::2])])


def signature(case, levels, rate, at):
    want = [text for _, text in heard(case, levels, rate, at, "signature")]

    def read(words):
        return ["".join("0123456789ACFHPU"[int(f"{w >> n & 15:04b}"[::-1], 2)] for n in (0, 4, 8, 12)) for w in words]
    yield Play("signals/signature_tap.s", {"uio0": "clk", "uio1": "data", "uio2": "start", "uio3": "stop"}, want, read)


LISTEN = {"uart": uart, "i2c": i2c, "spi": spi, "can": can, "usb_signalling": usb, "ps2": ps2, "ir_nec": nec, "ir_rc5": rc5,
          "ir_rc6": rc6, "ir_sirc": sirc, "em4100": em4100, "caliper": caliper, "wiegand": wiegand, "miller": miller,
          "qi": qi, "dsi": dsi, "swd": swd, "jtag": jtag, "am230x": am230x, "onewire_link": onewire, "mdio": mdio, "cec": cec,
          "usb_power_delivery": power, "rgb_led_ws281x": leds, "sae_j1850_vpw": j1850, "dali": dali, "dcf77": dcf77, "ook": weather,
          "pjdl": pjdl, "rc_encode": remote, "stepper_motor": stepper, "xy2-100": xy2, "flexray": flexray, "i2s": i2s,
          "signature": signature}


# names of Chameleon for decoders of sigrok
THEIRS = {"usb_ls": "usb_signalling", "i2c_target": "i2c", "spi_target": "spi", "dmx512": "uart", "ook_oregon": "ook", "xy2_100": "xy2-100"}

# wires and rates which Chameleon uses for recordings no test list of sigrok has, by a part of a path, and wires by names or a number
IR = "IR", "IR Toy IRRX", "IRToy IRRX", "D0", 0
ALSO = [("uart", part, {"rx": wire if isinstance(wire, tuple) else (wire,)}, {"baudrate": rate}) for part, wire, rate in [
    ("gps/", "TX", 9600), ("amulet", "Pin 1", 115200), ("6200-2nm", 0, 1200), ("cyrustek", "RX", 2400), ("rockband", "RX", 31250),
    ("falcosoft", "CH1", 31250), ("pan1321", 0, 115200), ("trekstor", "TX", 115200), ("ut-d04", "RX", 2400), ("ut61e", "SDO", 19200),
    ("va18b", "RX", 2400), ("flowmeter", "RXTX", 9600), ("wizmodbus", "RX", 9600), ("dmx512", ("DMX+", "DMX"), 250000)]] + [
    ("can", "nmea2000", {"can_rx": ("CAN_RX", 0)}, {"nominal_bitrate": 250000}), ("sae_j1850_vpw", "", {"data": ("D0",)}, {}),
    ("dcf77", "", {"data": ("DATA",)}, {}), ("ir_nec", "", {"ir": IR}, {}), ("ir_rc5", "", {"ir": IR}, {}), ("ir_rc6", "", {"ir": IR}, {}),
    ("ir_sirc", "", {"ir": IR}, {}), ("am230x", "dht11", {"sda": ("SDA", "RHT_IO")}, {"device": "dht11"}),
    ("am230x", "", {"sda": ("SDA", "RHT_IO")}, {}), ("ook", "", {"data": ("D0",)}, {}),
    ("pjdl", "", {"data": ("D0",)}, {"mode": 1}), ("caliper", "", {"clk": ("CLK",), "data": ("DATA",)}, {}),
    ("signature", "", {"start": ("START",), "stop": ("STOP",), "clk": ("CLOCK",), "data": ("DATA",)}, {}),
    ("xy2-100", "", {"clk": ("CLK",), "sync": ("SYNC",), "data": ("DATA",)}, {}), ("flexray", "", {"channel": ("A",)}, {}),
    ("i2s", "", {"sck": ("CLOCK",), "ws": ("FRAME",), "sd": ("DATA",)}, {}), ("rc_encode", "", {"data": ("D0",)}, {})]


def shared(theirs):
    """recordings of Chameleon's list by decoder and path, and one which this list has twice counts once"""
    return {(THEIRS.get(name, name), path): counts for name, found in theirs.items() for path, counts in found.items() if "#" not in path}


def also(dumps, theirs, have):
    """cases for recordings which only Chameleon's list has"""
    for decoder, path in sorted(shared(theirs).keys() - have):
        wires, options = next(((w, o) for name, part, w, o in ALSO if name == decoder and part in path), ({}, {}))
        names = {v: k for k, v in reversed(records.Record(pathlib.Path(dumps, path)).names.items())}
        at = {role: next((names.get(w, w) for w in wire if w in names or isinstance(w, int)), None) for role, wire in wires.items()}
        if not at or None in at.values():
            print("NO WIRES", decoder, path, at, names, file=sys.stderr)
        else:
            yield choose.Case(path, choose.KINDS.get(decoder, decoder), decoder, at, {k: str(v) for k, v in options.items()}, "their list")


def quality(case, levels, rate, at):
    """how finely a recording was sampled, its clock, and which share of data edges comes in a sample of a clock edge"""
    out = {"sample_ns": round(1e9 / rate, 1)}
    if case.decoder in CLOCKS:
        clock, moves = at[CLOCKS[case.decoder]], levels[1:] ^ levels[:-1]
        edges = numpy.flatnonzero(moves >> clock & 1)
        data = moves & (0xFF & ~sum(1 << w for r, w in at.items() if w == clock or r == "cs")) != 0
        if len(edges) > 20:
            pulses = numpy.sort(numpy.diff(edges))
            out["clock_mhz"] = round(rate / 2e6 / float(pulses[len(pulses) // 10]), 3)
        out["together"] = round(float(data[edges].sum() / max(1, data.sum())), 3)
    return out


def pads(play, levels, rate, at):
    """clocks and levels of our pads as play.cpp reads these"""
    moved = numpy.concatenate([[0], numpy.flatnonzero(levels[1:] != levels[:-1]) + 1])
    seen = numpy.full(len(moved), 0xFF, "i8")
    for pad, wire in play.pads.items():
        level = numpy.full(len(moved), wire) if isinstance(wire, int) else levels[moved].astype("i8") >> at[wire] & 1
        bit = int(pad[-1]) + (0 if pad.startswith("uio") else 8)
        seen = seen & ~(1 << bit) | (level if bit < 8 else 1 - level) << bit
    clocks = (moved * (CLK / rate / play.speed)).astype("u8")
    clocks[1:] += int(play.dark * CLK)
    return numpy.column_stack([clocks, seen])


def played(args, play, levels, rate, at):
    """clocks a play took, and what its program told"""
    text = "".join((replay.HERE.parent / f).read_text() for f in (play.program, *play.more))
    for old, new in play.edits:
        assert old in text, f"{play.program} has no {old}"
        text = text.replace(old, new)
    sent = replay.loaded(asm.assemble(text, play.program, play.defs), play.frames)
    end = len(levels) / rate / play.speed + args.rest + play.dark
    words, _, clocks = replay.play(args, sent, pads(play, levels, rate, at), int(end * CLK))
    return clocks, play.read([w for _, w in words])


def one(args, case):
    out = {"path": case.path, "decoder": case.decoder}
    record = records.Record(pathlib.Path(args.files[0], case.path))
    if not record.rate or record.rate < 1000 or not record.samples:
        return {**out, "group": "no rate"}
    if choose.MADE.search(case.path) or "misc/demo/" in case.path:
        out["group"] = "made by software"
        if (case.decoder, case.path) not in args.shared:
            return out
    if case.decoder == "can" and "can_fd" in case.path or case.kind == "usb" and case.bits() > 2e6:
        return {**out, "group": "no program of ours"}
    at = {role: i for i, role in enumerate(case.wires)}
    levels = record.window(list(case.wires.values()), replay.BEFORE, args.after * LONGER.get(case.decoder, 1 if case.decoder in choose.KINDS else 3))
    total, notes = collections.Counter(), []
    for play in LISTEN[case.decoder](case, levels, record.rate, at):
        clocks, got = played(args, play, levels, record.rate, at)
        total.update(messages=len(play.want), clocks=clocks, **judge.compare(play.want, got)._asdict())
        lost = [w for w in play.want if w not in got][:3]
        more = [w for w in got if w not in play.want][:3]
        notes += [f"sigrok {lost} ours {more}".replace(",", " ")] if lost or more else []
        out["program"] = play.program
    total.setdefault("messages", 0)
    if not total["messages"]:
        out["group"] = "sigrok finds nothing"
    return {**out, **total, **quality(case, levels, record.rate, at), "seconds": round(len(levels) / record.rate, 3),
            "slow": "yes" if replay.group(case, record, levels, {"any": [0]}, 0) else "", "note": " | ".join(notes)}


def safe(job):
    try:
        return one(*job)
    except Exception:
        return {"path": job[1].path, "decoder": job[1].decoder, "group": "failed", "note": traceback.format_exc()[-400:].replace("\n", " ")}


def whole(r):
    return not int(r["missing"] or 0) and not int(r["wrong"] or 0)


def table(rows, theirs):
    by = collections.defaultdict(list)
    for r in rows:
        if not r["group"]:
            by[r["decoder"], r["program"]].append(r)
    lines = []
    for (name, program), rs in sorted(by.items(), key=lambda i: (-len(i[1]), i[0])):
        fine = [r for r in rs if not r["slow"]]
        lines.append([name, program, len({choose.folder(r["path"]) for r in rs}), len(rs), sum(map(whole, rs)), len(fine), sum(map(whole, fine))]
                     + [sum(int(r[k] or 0) for r in rs) for k in ("messages", "missing", "wrong", "extra")])
    lines.append(["all", len({r["program"] for rs in by.values() for r in rs}), *(sum(n) for n in list(zip(*lines))[2:])])
    replay.grid(["protocol", "program", "devices", "recordings", "all heard", "sampled finely", "of these all heard",
                 "messages by sigrok", "missing", "wrong", "extra"], lines)
    print("left out", dict(collections.Counter(r["group"] for r in rows if r["group"])))
    if theirs:
        ours, lines = {(r["decoder"], r["path"]): r for r in rows if int(r["messages"] or 0)}, []
        for name in theirs:
            all_of = [(ours.get(k), n, k) for k, n in shared({name: theirs[name]}).items() if n[2]]
            both = [(r, n) for r, n, _ in all_of if r]
            if both:
                lines.append([name, len(both), sum(whole(r) for r, _ in both), sum(n[1] >= n[2] for _, n in both)])
            for r, n, (decoder, path) in all_of:
                if not r:
                    print("NOT PLAYED", path, decoder, sep="\t")
        replay.grid(["their program", "recordings of both", "all heard by ours", "all heard by theirs"],
                    lines + [["all", *(sum(n) for n in list(zip(*lines))[1:])]])
    for rs in by.values():
        for r in rs:
            if not whole(r):
                print("MISSED", r["path"], r["decoder"], *(r[k] for k in FIELDS[4:-1]), r["note"], sep="\t")
    for r in rows:
        if r["group"] == "failed":
            print("FAILED", r["path"], r["decoder"], r["note"], sep="\t")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*")
    p.add_argument("--table", action="store_true")
    p.add_argument("--theirs", help="results of Chameleon for its recordings")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(replay.HERE / "obj" / "kept"), help="folder with output of earlier plays")
    p.add_argument("--part", default="1/1")
    p.add_argument("--after", type=float, default=2.0, help="seconds played after a first change, or three times as many for slow protocols")
    p.add_argument("--rest", type=float, default=0.1, help="seconds in which wires stay as a recording left these")
    p.add_argument("--only", nargs="+", default=[""], help="parts of a path or decoders")
    p.add_argument("--out")
    args = p.parse_args()
    if args.table:
        theirs = json.loads(pathlib.Path(args.theirs).read_text()) if args.theirs else None
        return table([r for f in args.files for r in csv.DictReader(open(f))], theirs)
    chosen = [c for c in choose.cases(*args.files, LISTEN) if c.decoder in LISTEN]
    args.shared = set()
    if args.theirs:
        theirs = json.loads(pathlib.Path(args.theirs).read_text())
        args.shared = set(shared(theirs))
        chosen += also(args.files[0], theirs, {(c.decoder, c.path) for c in chosen})
    chosen = [c for c in chosen if any(o in c.path or o == c.decoder for o in args.only)]
    part, parts = map(int, args.part.split("/"))
    todo = sorted(chosen, key=lambda c: -replay.seconds(args, c))[part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out or os.devnull, "w", newline="") as f:
        files = [csv.DictWriter(o, FIELDS, restval="", lineterminator="\n") for o in (f, sys.stdout)]
        files[0].writeheader()
        for out in pool.map(safe, [(args, c) for c in todo]):
            for file in files:
                file.writerow(out)
            sys.stdout.flush()


if __name__ == "__main__":
    main()
