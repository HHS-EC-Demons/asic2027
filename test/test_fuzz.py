# SPDX-License-Identifier: Apache-2.0
"""random programs on rtl and on a reference model"""

import os
import re
import subprocess
import time
import traceback

import cocotb

import fuzz
from compare import OUT, WIRE, Bench, check

TURNS = 6           # input waves per image
CORES = os.cpu_count() or 1
PART = int(os.environ.get("FUZZ_PART", 0))
SECONDS = 100


def report(rtl, models, bad, lines):
    for x in bad[:lines]:
        print(f"FUZZ    {x}")
    for w in sorted({x.split()[0] for x in bad} & set(OUT.values())) if lines > 6 else ():
        for name, seen in ("rtl", rtl), ("model", models[0]):
            rows = seen.trace.get(WIRE.get(w, 8 + int(w[-1])), [])
            print(f"FUZZ    {w} {name} {[(k - rtl.zero, v) for k, v in rows[:25]]}")


async def many(b, profile, seconds, first, step):
    began, seed, wrong, threads, images = time.time(), first, [], 0, 0
    total = {"exact": 0, "loose": 0}
    kept, spent = {}, [0, 0, 0]
    while time.time() - began < seconds:
        images += 1
        for turn in range(TURNS):
            case = fuzz.case(seed, profile, turn)
            case.prog.data = {k: kept.get(k, 0) for k in range(case.mem[0][1])}
            try:
                rtl, models, bad, count = await check(b, case, load=turn == 0)
            except Exception:
                wrong.append((seed, turn))
                print(f"FUZZ {profile} seed {seed} turn {turn} stopped")
                traceback.print_exc()
                kept = {}
                break
            kept = rtl.mem
            spent = [a + b for a, b in zip(spent, rtl.took)]
            threads += len(case.starts)
            for k, v in count.items():
                total[k] += v
            if bad:
                print(f"FUZZ {profile} seed {seed} turn {turn} differs {len(bad)} times")
                report(rtl, models, bad, 6 if any(s == seed for s, _ in wrong) else 12)
                wrong.append((seed, turn))
        seed += step
    print(f"FUZZ {profile} {images} images, {threads} threads, {total}, {time.time() - began:.0f} s, "
          f"load run read {[round(x) for x in spent]}, {len(wrong)} differ")
    return wrong


def helpers():
    """same simulation once more for every other core, each with its own seeds"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MAKE", "MFLAGS", "COCOTB_RESULTS"))}
    out = []
    for i in range(1, CORES):
        log = open(f"fuzz_{i}.log", "w+")
        out.append((log, subprocess.Popen(["make", f"COCOTB_RESULTS_FILE=results_{i}.xml"], stdout=log,
                                          stderr=log, env=env | {"FUZZ_PART": str(i)})))
    return out


@cocotb.test()
async def programs(dut):
    team = helpers() if PART == 0 else []
    names = list(fuzz.PROFILES)
    wrong = []
    b = Bench(dut)
    await b.start()
    for name in names[PART::CORES]:
        wrong += await many(b, name, SECONDS / len(names[PART::CORES]), PART, CORES)
    for log, p in team:
        p.wait()
        log.seek(0)
        text = log.read()
        print(text[text.find("FUZZ"):])
        if not re.search(r" 0 differ", text) or re.search(r" [1-9]\d* differ", text):
            wrong.append("another core")
    assert not wrong, f"seeds and turns {wrong[:20]}"
