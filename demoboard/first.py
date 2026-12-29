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

from chip import Chip
from machine import Pin

KINDS = ["uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
ROLES = [("", "data", ""), ("clk", "data", "cs"), ("", "sda", "scl"), ("dm", "dp", ""), ("", "data", ""),
         ("tck", "tms", "tdo"), ("swclk", "swdio", ""), ("clk", "data", ""), ("", "data", "")]
RATES = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600,
         500000, 250000, 125000, 100000, 83333, 0, 0, 31250, 4800, 2400, 1200]
FLAG, PART = 126, 36        # a word for threads of sums and talk, and instructions of one thread in sums
CHECKS = []


class Fail(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Fail(text)


def check(threads):
    """a check which needs so many threads"""
    def keep(f):
        CHECKS.append((f, threads))
        return f
    return keep


def words(n):
    return [random.getrandbits(16) for _ in range(n)]


def differ(got, want):
    """places where two lists of words differ"""
    return [i for i in range(len(want)) if i >= len(got) or got[i] != want[i]]


@check(1)
def port(c, log):
    """100 reads of its status give version 2027, no thread runs and all 8 queues are empty"""
    c.reset()
    seen = [c.status() for _ in range(100)]
    wrong = [s for s in seen if s[0] or s[3] != 0xFF00 or s[5] != 0x2027]
    log("status", seen[0], "wrong", len(wrong), wrong[:1])
    need(not wrong, f"{len(wrong)} of 100 reads are wrong")
    return "100 of 100"


@check(1)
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


@check(1)
def pins(c, log):
    """each of 14 outputs goes low and high alone, and each of 13 inputs is read at both levels"""
    c.reset()
    c.load("pins")
    c.go()
    free = [i for some in c.joined for i in some if i < 13]     # uio first, then ui
    outs = [("uo" + str(i), c.uo[i], None) for i in range(6)] + [("uio" + str(i), c.io[i], i) for i in range(8)]
    seen = [(name, pin, i) for name, pin, i in outs if i is None or i in free]
    log("held", c.held, "joined", [some for some in c.joined if len(some) > 1])

    def look():
        time.sleep_us(20)
        return [pin() for _, pin, _ in seen]
    bad, looks, rest = [], 1, [int(i is None or c.pulls[i] == Pin.PULL_UP) for _, _, i in seen]
    if c.alone:
        bad += [name + " held" for name in c.held] + [str(some) + " joined" for some in c.joined if len(some) > 1]
    wrong = [name for (name, _, _), level, v in zip(seen, look(), rest) if level != v]
    if wrong:
        bad.append(" ".join(wrong) + " wrong at rest")
    for name, pin, i in outs:
        if i is not None and i not in free:
            c.push(0, [1])              # our chip leaves out a wire which somebody else holds
            continue
        at = seen.index((name, pin, i))
        c.push(0, [0])
        if look() != rest[:at] + [0] + rest[at + 1:]:
            bad.append(name + " low")
        if i is not None:               # so only our chip can make it high
            pin.init(Pin.IN, Pin.PULL_DOWN)
        c.push(0, [0])
        if look() != rest[:at] + [1] + rest[at + 1:]:
            bad.append(name + " high")
        if i is not None:
            pin.init(Pin.IN, c.pulls[i])
            c.push(0, [0])              # and lets go of it
        looks += 2
    wires = c.io + c.ui[:5]
    groups = [some for some in c.joined if some[0] < 13]
    for some in groups:                 # one of several joined wires drives all of these
        wires[some[0]].init(Pin.OUT)
    for one in range(len(groups)):
        for turned in (0, 1):
            want = mask = 0
            for k, some in enumerate(groups):
                v = int(k == one) ^ turned
                wires[some[0]](v)
                for i in some:
                    want, mask = want | v << i, mask | 1 << i
            c.push(0, [0])
            got = c.pull(1)[0]
            if got is None or got & mask != want:
                bad.append("inputs " + hex(want) + " read as " + str(got))
            looks += 1
    c.quiet()
    log("wrong", bad)
    need(not bad, f"{len(bad)} of {looks} looks are wrong, first {bad[0] if bad else ''}")
    return f"{looks} of {looks} looks"


@check(1)
def slots(c, log):
    """all 14 threads keep 5 random numbers each at once, then each bit turned"""
    wrong, sets = 0, [words(5) for _ in range(c.slots)]
    for turn in range(2):
        c.reset()
        c.load("slots")
        sets = [[w ^ 0xFFFF for w in some] for some in sets]
        for some in sets:
            c.go()
            c.push(0, some)
        alive = c.status()[0]
        bad = [i for i in range(c.slots) if c.registers(i, 0, 5) != sets[i]]
        log("turn", turn, "alive", alive, "wrong slots", bad)
        wrong += len(bad) or int(alive != (1 << c.slots) - 1)
    need(not wrong, f"{wrong} of {2 * c.slots} slots are wrong")
    return f"{c.slots} of {c.slots} slots, twice"


@check(2)
def race(c, log):
    """of 14 guesses only a right one is left, for each of 14 secret numbers, and none if all are false"""
    c.reset()
    c.load("race")
    c.go()
    want = list(range(c.slots)) + [99, c.slots - 1, c.slots // 2 - 1, 1234, 0]
    random_order = sorted(range(len(want)), key=lambda _: random.getrandbits(16))
    bad = []
    for i in random_order:
        c.push(0, [want[i]])
        got = c.drain(1, 1, 10)
        if got != [want[i] if want[i] < c.slots else 255]:
            bad.append((want[i], got))
    log("wrong", bad)
    need(not bad, f"{len(bad)} of {len(want)} races are wrong, first {bad[0] if bad else ''}")
    return f"{len(want)} of {len(want)}"


@check(1)
def stops(c, log):
    """a host stops some of 14 endless threads, and each one started in a free slot calls its host on uo6"""
    c.reset()
    c.load("stop")
    for _ in range(c.slots):
        c.go()
    every = alive = (1 << c.slots) - 1
    bad = []
    for turn in range(12):
        some = random.getrandbits(c.slots) if turn else 0
        c.stop(some)
        alive &= every ^ some
        seen = c.status()
        if seen[:2] != [alive, alive] or seen[4] or c.uo[6]():
            bad.append((turn, "stop", some, seen))
        for _ in range(2 if alive != every else 0):
            c.go(1)
            alive |= alive + 1 & every              # lowest slot which is free
            called = c.uo[6]()
            seen = c.status()                       # which ends this call
            if not called or c.uo[6]() or seen[:2] != [alive, alive] or not seen[4]:
                bad.append((turn, "call", called, seen))
            if alive == every:
                break
    log("wrong", bad)
    need(not bad, f"{len(bad)} answers are wrong, first {bad[0] if bad else ''}")
    return "12 of 12 stops"


@check(1)
def sums(c, log):
    """all threads at once put 5 numbers each through 24 random steps, twice 3 times"""
    wrong = total = 0
    for name in ("sums0", "sums1"):
        c.reset()
        c.load(name)
        for begin, end in c.programs[name]["sets"]:
            c.write(FLAG, [0])
            for i in range(c.slots):
                c.write(256 + 16 * i, begin[5 * i:5 * i + 5])
                c.go(PART * i)
            c.write(FLAG, [1])                      # and all go on
            time.sleep_us(400)
            alive, got = c.status()[0], []
            for i in range(c.slots):
                got += c.read(256 + 16 * i, 5)
            bad = differ(got, end)
            log(name, "alive", alive, "wrong numbers", bad)
            wrong, total = wrong + (len(bad) or int(alive > 0)), total + len(end)
    need(not wrong, f"{wrong} of {total} numbers are wrong")
    return f"{total} of {total} numbers"


@check(2)
def talk(c, log):
    """7 threads each send 4 words to one of 7 others over nets and free wires, 16 times in line codings of their own"""
    c.reset()
    c.load("talk")
    codings, n = c.programs["talk"]["codings"], c.slots // 2
    right = tried = 0
    for turn in range(16):
        nets, free, rows, sent = [16, 17, 18, 19], [some[0] for some in c.joined if some[0] < 8 and len(some) == 1], [], []
        for kind, says, hears in codings[turn * n:turn * n + n]:
            if len(nets) + len(free) < 2:
                break
            a = nets.pop() if kind == "pull up" or not free else free.pop()
            b = a if kind != "two" else free.pop() if free else nets.pop()
            clocks = 40 + random.getrandbits(6)     # at faster rates 14 busy threads come late for a first bit
            sent.append(words(4))
            two = [[31 | (31 if a == b else b) << 5 | a << 10, says, clocks, says & 32] + sent[-1],
                   [0x8000 | b | a << 5 | 31 << 10, hears, clocks, hears & 1, 0, 0, 0, 0]]
            rows += two[turn % 2] + two[1 - turn % 2]       # each thread talks and listens in turn
        c.write(FLAG, [0])
        c.write(0, rows)
        for _ in range(2 * len(sent)):
            c.go()
        c.write(FLAG, [1])
        c.write(FLAG, [3])
        time.sleep_ms(1 + 15 // c.mhz)
        alive, got = c.status()[0], [c.read(16 * i + 12 - 8 * (turn % 2), 4) for i in range(len(sent))]
        log("alive", alive, "sent", sent, "heard", got, "rows", rows)
        right += sum(a == b for a, b in zip(got, sent)) if not alive else 0
        tried += len(sent)
    need(right == tried, f"{right} of {tried} right")
    return f"{right} of {tried}"


def serial(data, wire, clocks, ratio, turned=0):
    """a wave with bytes of a uart, 8 bits and no parity, at so many clocks a bit, each one ratio clocks of an RP2350"""
    out, at, rest = array("I"), 6000.0, 15 if not turned else 15 ^ 1 << wire
    level, begin = 1, 0
    for byte in data:
        for i in range(10):
            bit = 0 if not i else 1 if i == 9 else byte >> i - 1 & 1
            if bit != level:
                now = round(at)
                out.append((rest if level else rest ^ 1 << wire) | ratio * (now - begin) - 3 << 4)
                level, begin = bit, now
            at += clocks
    out.append(rest | ratio * round(at + 6000 - begin) - 3 << 4)
    return out


@check(2)
def pairs(c, log):
    """our chip finds 8 of 32 rates and polarities of a uart by two guesses at a time, and tells each byte"""
    c.reset()
    c.load("pairs")
    rates, right = c.programs["pairs"]["data"][0][1], 0
    for _ in range(8):
        n, sent = random.getrandbits(5), bytes(random.getrandbits(8) for _ in range(24))
        clocks = rates[n & 15]
        c.reset()
        c.data("pairs")
        c.wave(serial(sent, 0, clocks, c.ratio, n >> 4), 4)         # a wire which starts to rest before our chip looks
        c.go()
        # a wrong guess ends 10 bits after a last change at its latest, so all 32 need 160000 clocks at most
        got = c.drain(1, 25, (200000 + 240 * clocks) // (c.mhz * 1000))
        c.quiet()
        ok = got == [n] + list(sent)
        log("right" if ok else "wrong", clocks, "clocks a bit", ["upright", "inverted"][n >> 4], [] if ok else got)
        right += ok
    need(right == 8, f"{right} of 8 right")
    return "8 of 8"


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


@check(14)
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


@check(14)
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
        c.wave(serial(sent, wire, c.mhz * 1e6 / baud, c.ratio))
        got = c.drain(1, 43, 60)
        c.quiet()
        told = got[42] & 15 if len(got) == 43 and got[42] >> 4 == 0x800 else None
        same = bytes(w & 255 for w in got[2:42]) == sent
        log(name, "on wire", wire, "at", baud, "said", told, "on", rate(got), "bytes", "same" if same else got[2:42])
        right += told == min(i, 10) and same and rate(got) == f"wire {wire} at {baud}"
    need(right == len(shown), f"{right} of {len(shown)} right")
    return f"{right} of {len(shown)}"


def sweep(top=75, step=3, c=None):
    """highest clock at which some checks pass, an RP2350 is made for 150 MHz and needs twice as much as our chip"""
    c, good = c or Chip(), 0
    usual = c.mhz
    for mhz in range(usual, top + 1, step):
        c.clock(mhz)
        try:
            for f in (port, memory, slots, race):
                f(c, lambda *_: None)
            if c.slots < 14:
                pairs(c, lambda *_: None)
            else:
                names(c, lambda *_: None, 0, 9)
        except Fail as e:
            print(mhz, "MHz failed,", f.__name__, e)
            break
        print(mhz, "MHz passed")
        good = mhz
    c.clock(usual)
    return good


def run(c, only, stop, log):
    passed = failed = 0
    for one, threads in CHECKS:
        if only and one.__name__ != only or threads > c.slots:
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
    return passed, failed


def main(only=None, stop=False, c=None):
    c = c or Chip()
    with open("first.log", "w") as f:
        passed, failed = run(c, only, stop, lambda *what: print(*what, file=f))
    print(passed, "passed,", failed, "failed, all answers are in first.log")
    return not failed
