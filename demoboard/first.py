# SPDX-License-Identifier: Apache-2.0
"""checks for a finished chip on its first day, with nothing wired to its board

import first; first.main()              # all checks
import first; first.main("names")       # one of them
import first; first.main(stop=True)     # up to a first one that fails
import first; first.sweep(75)           # raise its clock to 75 MHz, or until a check fails
"""

import json
import random
import time
from array import array

import machine

from chip import Chip

KINDS = ["uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
ROLES = [("", "data", ""), ("clk", "data", "cs"), ("", "sda", "scl"), ("dm", "dp", ""), ("", "data", ""),
         ("tck", "tms", "tdo"), ("swclk", "swdio", ""), ("clk", "data", ""), ("", "data", "")]
RATES = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600,
         500000, 250000, 125000, 100000, 83333, 0, 0, 31250, 4800, 2400, 1200]
CHECKS = []


class Fail(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Fail(text)


def check(f):
    CHECKS.append(f)
    return f


def words(n):
    return [random.getrandbits(16) for _ in range(n)]


def differ(got, want):
    """places where two lists of words differ"""
    return [i for i in range(len(want)) if i >= len(got) or got[i] != want[i]]


@check
def port(c, log):
    """100 reads of its status give version 2027, no thread runs and all 8 queues are empty"""
    c.reset()
    seen = [c.status() for _ in range(100)]
    wrong = [s for s in seen if s[0] or s[3] != 0xFF00 or s[5] != 0x2027]
    log("status", seen[0], "wrong", len(wrong), wrong[:1])
    need(not wrong, f"{len(wrong)} of 100 reads are wrong")
    return "100 of 100"


@check
def memory(c, log):
    """512 data and 512 tape words hold random words, then each bit turned, and 510 program words give their numbers"""
    c.reset()
    wrong = total = 0
    for name, at in (("data", 0), ("tape", 0x200)):
        some = words(512)
        for turn in range(2):
            some = [w ^ 0xFFFF for w in some]
            c.write(at, some)
            bad = differ(c.read(at, 512), some)
            log(name, "turn", turn, "wrong words", bad)
            wrong, total = wrong + len(bad), total + 512
    for turn in ("words0", "words1"):
        c.reset()
        c.load(turn)
        c.go()
        want = c.programs[turn]["says"]
        bad = differ(c.drain(1, len(want), 100), want)
        log("program", turn, "wrong words", bad)
        wrong, total = wrong + len(bad), total + len(want)
    need(not wrong, f"{wrong} of {total} words are wrong")
    return f"0 of {total} words wrong"


@check
def pins(c, log):
    """each of 14 outputs goes low and high alone, and each of 13 inputs is read at both levels"""
    c.reset()
    c.load("pins")
    c.go()
    outs = [("uo" + str(i), c.uo[i]) for i in range(6)] + [("uio" + str(i), c.io[i]) for i in range(8)]

    def look():
        time.sleep_us(20)
        return [pin() for _, pin in outs]
    bad, high = [], [1] * len(outs)
    low = [name for (name, _), level in zip(outs, look()) if not level]
    if low:
        bad.append(" ".join(low) + " low at rest")
    for i, (name, pin) in enumerate(outs):
        c.push(0, [0])
        if look() != high[:i] + [0] + high[i + 1:]:
            bad.append(name + " low")
        if i > 5:                       # so only our chip can make it high
            pin.init(machine.Pin.IN, machine.Pin.PULL_DOWN)
        c.push(0, [0])
        if look() != high:
            bad.append(name + " high")
        if i > 5:
            pin.init(machine.Pin.IN, machine.Pin.PULL_UP)
            c.push(0, [0])              # and lets go of it
    wires = c.io + c.ui[:5]
    for pin in c.io:
        pin.init(machine.Pin.OUT)
    for want in [1 << i for i in range(13)] + [0x1FFF ^ 1 << i for i in range(13)]:
        for i, pin in enumerate(wires):
            pin(want >> i & 1)
        c.push(0, [0])
        got = c.drain(1, 1, 10)
        if not got or got[0] & 0x1FFF != want:
            bad.append("inputs " + hex(want) + " read as " + str(got))
    c.quiet()
    log("wrong", bad)
    need(not bad, f"{len(bad)} of {len(outs) * 2 + 27} looks are wrong, first {bad[0] if bad else ''}")
    return f"{len(outs) * 2 + 27} of {len(outs) * 2 + 27} looks"


@check
def slots(c, log):
    """14 threads keep 5 random numbers each at once, then each bit turned"""
    wrong, sets = 0, [words(5) for _ in range(14)]
    for turn in range(2):
        c.reset()
        c.load("slots")
        sets = [[w ^ 0xFFFF for w in some] for some in sets]
        for some in sets:
            c.go()
            c.push(0, some)
        alive = c.status()[0]
        bad = [i for i in range(14) if c.registers(i, 0, 5) != sets[i]]
        log("turn", turn, "alive", hex(alive), "wrong slots", bad)
        wrong += len(bad) + (alive != 0x3FFF)
    need(not wrong, f"{wrong} slots are wrong")
    return "14 of 14 slots, twice"


@check
def race(c, log):
    """of 14 guesses only a right one is left, for each of 14 secret numbers, and none if all are false"""
    c.reset()
    c.load("race")
    c.go()
    want = list(range(14)) + [99, 13, 6, 1234, 0]
    random_order = sorted(range(len(want)), key=lambda _: random.getrandbits(16))
    bad = []
    for i in random_order:
        c.push(0, [want[i]])
        got = c.drain(1, 1, 10)
        if got != [want[i] if want[i] < 14 else 255]:
            bad.append((want[i], got))
    log("wrong", bad)
    need(not bad, f"{len(bad)} of {len(want)} races are wrong, first {bad[0] if bad else ''}")
    return f"{len(want)} of {len(want)}"


def said(got):
    """a name with its wires and rate, from two words of programs/nine.s"""
    if len(got) < 2 or not 1 <= got[0] <= 9:
        return "no name"
    kind, at = got[0] - 1, got[1]
    fields = [(role, (at >> shift & 31) - 20) for role, shift in zip(ROLES[kind], (10, 5, 0)) if role]
    text = KINDS[kind] + "".join(f" {role}{wire}" for role, wire in fields)
    if KINDS[kind] == "jtag":
        text += f" tdi{6 - sum(wire for _, wire in fields)}"
    if KINDS[kind] in ("uart", "can"):
        text += " " + str(RATES[at & 31]) if at & 31 < len(RATES) else " ?"
    return text + (" turned" if at >> 15 else "")


def rate(got):
    """wire and rate of a uart, from two words of programs/number.s"""
    if len(got) < 2 or not 5 <= got[0] < 8:
        return "no rate"
    return f"wire {got[1] & 3} at {RATES[1:][(got[0] - 5) * 3 + (got[1] >> 2)]}"


def one_name(c, case, data, log):
    """a hidden device talks, and our chip tells its name"""
    c.reset()
    c.data("nine")
    c.wave(data)
    if case["late"]:
        time.sleep_ms(case["late"])
    c.go()
    got = c.drain(1, 2, case["ms"])
    c.quiet()
    ok = set(said(got).split()) in [set(text.split()) for text in case["right"]]
    log("right" if ok else "wrong", case["right"][0], "late", case["late"], "said", said(got), got)
    return ok


@check
def names(c, log, first=0, end=99):
    """our chip names 36 hidden devices with wires and rate, 4 for each of nine protocols, 2 of these in mid traffic"""
    with open("cases.json") as f:
        cases = json.load(f)
    c.reset()
    c.load("nine")
    right = 0
    with open("cases.bin", "rb") as f:
        f.seek(sum(4 * case["words"] for case in cases[:first]))
        cases = cases[first:end]
        for case in cases:
            data = array("I", bytes(4 * case["words"]))
            f.readinto(data)
            right += any(one_name(c, case, data, log) for _ in range(2))        # over again if it is not right
    need(right == len(cases), f"{right} of {len(cases)} right")
    return f"{right} of {len(cases)}"


def serial(data, wire, clocks):
    """a wave with bytes of a uart, 8 bits and no parity, at so many clocks a bit"""
    out, last, at = array("I"), 0, 6000.0
    level, begin = 1, 0
    for byte in data:
        for i in range(10):
            bit = 0 if not i else 1 if i == 9 else byte >> i - 1 & 1
            if bit != level:
                now = round(at)
                out.append((15 if level else 15 ^ 1 << wire) | 2 * (now - begin) - 3 << 4)
                level, begin = bit, now
            at += clocks
    out.append(15 | 2 * round(at + 6000 - begin) - 3 << 4)
    return out


@check
def digits(c, log, first=0, end=99):
    """our chip reads 10 drawn digits and calls 4 other drawings none, at an unknown rate on any of 4 wires"""
    right, shown = 0, list(enumerate(c.programs["number"]["shown"]))[first:end]
    c.reset()
    c.load("number")
    for i, (name, dots) in shown:
        wire, baud = random.getrandbits(2), [38400, 57600, 115200][random.getrandbits(8) % 3]
        c.reset()
        c.data("number")
        c.go()
        sent = b"hi chip " + bytes(int(dots[k:k + 2], 16) for k in range(0, 64, 2))
        c.wave(serial(sent, wire, c.mhz * 1e6 / baud))
        got = c.drain(1, 43, 60)
        c.quiet()
        told = got[42] & 15 if len(got) == 43 and got[42] >> 4 == 0x800 else None
        same = bytes(w & 255 for w in got[2:42]) == sent
        log(name, "on wire", wire, "at", baud, "said", told, "on", rate(got), "bytes", "same" if same else got[2:42])
        right += told == min(i, 10) and same and rate(got) == f"wire {wire} at {baud}"
    need(right == len(shown), f"{right} of {len(shown)} right")
    return f"{right} of {len(shown)}"


def sweep(top=75, step=3):
    """highest clock at which four checks pass, an RP2350 needs twice as much and is made for 150 MHz"""
    c, good = Chip(), 0
    for mhz in range(60, top + 1, step):
        c.clock(mhz)
        try:
            for f in (port, memory, slots, race):
                f(c, lambda *_: None)
            names(c, lambda *_: None, 0, 9)
        except Fail as e:
            print(mhz, "MHz failed,", f.__name__, e)
            break
        print(mhz, "MHz passed")
        good = mhz
    c.clock(60)
    return good


def main(only=None, stop=False):
    c, passed, failed = Chip(), 0, 0
    with open("first.log", "w") as f:
        def log(*what):
            print(*what, file=f)
        for one in CHECKS:
            if only and one.__name__ != only:
                continue
            log("check", one.__name__)
            try:
                text, state = one(c, log), "passed"
            except Fail as e:
                text, state = str(e), "failed"
            passed, failed = passed + (state == "passed"), failed + (state == "failed")
            log(state, text)
            print(f"{one.__name__:9}{state}  {text}")
            if failed and stop:
                break
    print(passed, "passed,", failed, "failed, all answers are in first.log")
    return not failed
