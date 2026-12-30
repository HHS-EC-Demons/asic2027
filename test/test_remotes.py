# SPDX-License-Identifier: Apache-2.0
"""four infrared remotes, a receiver part and four receivers at once on one chip, 8 times as fast as outside"""

import os
import random
import re

import cocotb

import ir
from chip import ROOT, fresh
from pulse import now, start_all, trace_uo, us

FAST = 8
# constants of each program which hold a time
TIMES = {"nec_tx": "UNIT ON OFF", "nec_rx": "LONG MID LIMIT PAST", "rc5_tx": "HALF ON OFF", "rc5_rx": "STEP LIMIT LOOK",
         "rc6_tx": "T ON OFF", "rc6_rx": "T LONG LIMIT SOON", "sirc_tx": "T ON OFF", "sirc_rx": "MID LIMIT SOON", "ir_part": "GONE"}
KHZ = {"nec": 38, "rc5": 36, "rc6": 36, "sirc": 40}
RESTS = {"nec_tx": dict(FRAME=128), "rc5_tx": dict(REST=12), "rc6_tx": dict(REST=24)}       # short ones save time here
APART = {"nec": 72000, "rc5": 37000, "rc6": 34000, "sirc": 45000}      # us from one frame of a sender to a next


def frame(kind, words):
    """on and off times of one frame, words are those of a sender's queue"""
    if kind == "nec":
        return ir.nec(*words, words[1] > 255)
    if kind == "sirc":
        return ir.sirc(words[1] | sum(words[2:]) << 16, words[0])
    return getattr(ir, kind)(*words)


def code(rnd, kind):
    """random words of a sender"""
    if kind == "nec":
        a = rnd.choice([rnd.randrange(256), rnd.randrange(0x100, 0x10000)])
        if a > 255 and a >> 8 ^ a & 255 == 255:
            a ^= 1                      # two bytes which are no inverse of each other
        return [rnd.randrange(256), a]
    if kind == "sirc":
        n = rnd.choice([12, 15, 20])
        v = rnd.randrange(1 << n)
        return [n, v & 0xFFFF] + [v >> 16] * (n > 16)
    return [rnd.randrange(1 << 13)] if kind == "rc5" else [rnd.randrange(2), rnd.randrange(1 << 16)]


async def carrier(c, times, khz, rate):
    """an outside remote, its light on for a third of each cycle"""
    at, period = now(), 1000 / khz / FAST
    for i, d in enumerate(times):
        end = at + d * rate / FAST
        if i % 2 == 0:
            for k in range(round((end - at) / period)):
                for level, t in ((1, at + k * period), (0, at + (k + 1 / 3) * period)):
                    await us(t - now())
                    c.set_ui(0, level)
        at = end
    await us(at - now())


async def said(c, q):
    """all words of a queue"""
    out = []
    while (v := (await c.pull(q))[0]) is not None:
        out.append(v)
    return out


def own(name):
    """constants of a program for our faster clock of events"""
    with open(os.path.join(ROOT, "programs", name + ".s")) as f:
        text = f.read()
    return {k: round(int(re.search(rf"\.equ {k} (\d+)", text)[1]) / FAST) for k in TIMES[name].split()} | RESTS.get(name, {})


async def one_of(c, kind, want):
    """words come out of one receiver, and no other says anything"""
    got = [await said(c, 4 + q) for q in range(4)]
    assert got == [want if k == kind else [] for k in KHZ], f"{kind} {want} gave {got}"


@cocotb.test()
async def four_remotes(dut):
    """our chip plays four remotes and a receiver part, and hears four outside ones, all at once"""
    rnd = random.Random(4)
    c = await fresh(dut)
    c.set_ui(0, 0)
