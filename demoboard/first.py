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
