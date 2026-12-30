# SPDX-License-Identifier: Apache-2.0
"""four infrared remotes, a receiver part and four receivers at once on one chip, 8 times as fast as outside"""

import os
import random
import re

import cocotb
from cocotb.triggers import First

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


async def pad(c, bit):
    """a pad gives its own level back to our chip"""
    while True:
        c.set_uio(bit, c.uio_level(bit))
        await First(c.dut.uio_out.value_change, c.dut.uio_oe.value_change)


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
    cocotb.start_soon(pad(c, 0))
    kinds = list(KHZ)
    size = await start_all(
        c, ("ir_part", {}, own("ir_part")),
        *[(f"{k}_tx", {"net0": f"net{i}", 0: i}, own(f"{k}_tx")) for i, k in enumerate(kinds)],
        *[(f"{k}_rx", {"ui0": "uio0", 1: 4 + i}, own(f"{k}_rx")) for i, k in enumerate(kinds)])
    out = trace_uo(c, 0)
    await us(1000)
    turns = kinds * 3
    rnd.shuffle(turns)
    for kind in turns:
        # an outside remote, 2 percent fast or slow, while our own sender lights its lamp
        heard, sent = code(rnd, kind), code(rnd, kind)
        del out.edges[:-1]
        ready = now() + (APART[kind] + 9000) / FAST
        job = cocotb.start_soon(carrier(c, frame(kind, heard), KHZ[kind], rnd.uniform(0.98, 1.02)))
        await c.push(kinds.index(kind), sent)
        await job
        await us(ready - now())
        await one_of(c, kind, heard)
        ir.check([FAST * t for t in ir.spans(ir.bursts(out, FAST * KHZ[kind]))], frame(kind, sent), KHZ[kind])
    s = await c.status()
    assert s["late"] == 0
    dut._log.info(f"REMOTES {size} instructions, {bin(s['alive']).count('1')} threads, {len(turns)} codes each way")


# frames an older receiver of ours took for another kind, among others at their limits
ODD = [("rc6", [0, 20833], 1, 0), ("sirc", [15, 0x4DA4], 1.05, ir.SHORTEST), ("rc5", [0x1175], 0.98, ir.LONGEST),
       ("sirc", [20, 0x4846, 3], 1.02, ir.SHORTEST), ("nec", [0x5A, 0x0F], 1.05, ir.SHORTEST), ("sirc", [12, 0x0B5], 0.95, ir.LONGEST),
       ("rc6", [1, 0xFF00], 1.02, ir.SHORTEST), ("rc5", [0x0AAA], 1.02, ir.SHORTEST), ("sirc", [12, 0x3D0], 1, 0)]


@cocotb.test()
async def odd_frames(dut):
    """bursts as long or as short as a receiver part may make them, for four receivers at once"""
    c = await fresh(dut)
    c.set_ui(0, 1)
    await start_all(c, *[(f"{k}_rx", {1: 4 + i}, own(f"{k}_rx")) for i, k in enumerate(KHZ)])
    await us(1000)
    for kind, words, rate, stretch in ODD:
        await ir.play(lambda v: c.set_ui(0, v), [t / FAST for t in frame(kind, words)], rate, stretch / FAST)
        await us(9000 / FAST)
        await one_of(c, kind, words)
    assert (await c.status())["late"] == 0
