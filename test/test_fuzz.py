# SPDX-License-Identifier: Apache-2.0
"""random programs on rtl and on a reference model"""

import os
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


async def many(dut, profile, seconds, first, step):
    b = Bench(dut)
    await b.start()
    began, seed, wrong, threads, images = time.time(), first, [], 0, 0
    total = {"exact": 0, "loose": 0}
    kept, spent = {}, 0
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
            spent += rtl.took
            threads += len(case.starts)
            for k, v in count.items():
                total[k] += v
            if bad:
                print(f"FUZZ {profile} seed {seed} turn {turn} differs {len(bad)} times")
                report(rtl, models, bad, 6 if any(s == seed for s, _ in wrong) else 12)
                wrong.append((seed, turn))
        seed += step
    print(f"FUZZ {profile} {images} images, {threads} threads, {total}, {spent:.0f} of "
          f"{time.time() - began:.0f} s on rtl, {len(wrong)} differ")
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
    wrong = await many(dut, names[PART % len(names)], SECONDS, PART, CORES)
    for log, p in team:
        p.wait()
        log.seek(0)
        text = log.read()
        print(text[text.find("FUZZ"):])
        assert " 0 differ" in text, "another core found a difference"
    assert not wrong, f"seeds and turns {wrong[:20]}"
