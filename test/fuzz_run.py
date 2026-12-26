# SPDX-License-Identifier: Apache-2.0
"""runs random programs on rtl and on a reference model for a set time, on every core

FUZZ_SEED="bursts 12 3" make COCOTB_TEST_MODULES=test_fuzz    # one image and one set of waves
"""

import os
import pickle
import subprocess
import time
import traceback
from collections import Counter

import cover
import fuzz
from compare import OUT, WIRE, Bench, check

TURNS = 6           # sets of input waves for each image
CORES = os.cpu_count() or 1
PART = int(os.environ.get("FUZZ_PART", 0))
ONE = os.environ.get("FUZZ_SEED")
# a run started by hand takes longer and goes on where others stopped
BY_HAND = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
SECONDS = 3000 if BY_HAND else 240
FIRST = int(os.environ.get("GITHUB_RUN_NUMBER", 0)) * 10000 if BY_HAND else 0


def report(name, rtl, model, bad):
    print(f"FUZZ {name} differs {len(bad)} times")
    for x in bad[:12]:
        print(f"FUZZ    {x}")
    for w in sorted({x.split()[0] for x in bad} & set(OUT.values())):
        for who, seen in ("rtl", rtl), ("model", model):
            rows = seen.trace.get(WIRE.get(w, 8 + int(w[-1])), [])
            print(f"FUZZ    {w} {who} {[(k - rtl.zero, v) for k, v in rows[:30]]}")


class Tally:
    def __init__(self):
        self.images = self.runs = self.threads = self.clocks = self.off = 0
        self.count, self.time = Counter(), Counter()
        self.wrong = []

    def add(self, other):
        for k, v in vars(other).items():
            setattr(self, k, getattr(self, k) + v)

    def __str__(self):
        took = ", ".join(f"{k} {v:.0f} s" for k, v in self.time.items())
        return (f"{self.images} images, {self.runs} runs, {self.threads} thread runs, "
                f"{self.clocks} clocks, "
                f"{self.count['exact']} exact and {self.count['loose']} loose results, "
                f"{self.count['replayed']} results replayed, {self.off} replays off by tape, {took}, "
                f"{len(self.wrong)} differ")


async def one(b, tally, seed, profile, turn, kept, load):
    """returns shared memory after a run, which its next run starts from"""
    name = f"{profile} {seed} {turn}"
    case = fuzz.case(seed, profile, turn)
    case.prog.data = {k: kept.get(k, 0) for k in range(case.mem[0][1])}
    try:
        rtl, models, bad, count = await check(b, case, load, cover=cover.Cover)
    except Exception:
        print(f"FUZZ {name} stopped")
        traceback.print_exc()
        tally.wrong.append(name)
        return {}
    tally.runs += 1
    tally.threads += len(case.starts)
    tally.clocks += case.end
    tally.count.update(count)
    tally.time.update(rtl.took)
    # play from tape has no exact speed
    off = [x for x in rtl.off if profile != "tape" or not fuzz.by_tape(x)]
    if not off:
        bad = [x for x in bad if fuzz.by_tape(x)]       # a replay settled all others
    if bad or off:
        report(name, rtl, models[0], bad)
        report(name + " replay", rtl, models[-1], rtl.off)
        tally.wrong.append(name)
    tally.off += bool(rtl.off)
    return rtl.mem


async def many(b, profiles, tally):
    began, i, kept = time.time(), PART, {}
    while time.time() - began < SECONDS:
        profile = profiles[i // CORES % len(profiles)]
        for turn in range(1 if profile == "idle" else TURNS):
            kept = await one(b, tally, FIRST + i, profile, turn, kept, turn == 0)
            if not kept:
                break
        tally.images += 1
        i += CORES


def helpers():
    """same simulation once more for every other core, each with its own seeds"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MAKE", "MFLAGS", "COCOTB_RESULTS"))}
    for i in range(1, CORES):
        log = open(f"fuzz_{i}.log", "w+")
        yield i, log, subprocess.Popen(["make", f"COCOTB_RESULTS_FILE=results_{i}.xml"], stdout=log, stderr=log,
                                       env=env | {"FUZZ_PART": str(i)})


async def run(dut, *profiles):
    tally = Tally()
    team = list(helpers()) if PART == 0 and not ONE else []
    b = Bench(dut)
    await b.start()
    if ONE:
        profile, seed, turn = ONE.split()
        await one(b, tally, int(seed), profile, int(turn), {}, True)
    else:
        await many(b, profiles, tally)
    hits = cover.Cover.hits
    if PART:
        with open(f"fuzz_{PART}.pickle", "wb") as f:
            pickle.dump((tally, hits), f)
    for i, log, p in team:
        p.wait()
        log.seek(0)
        print("".join(x for x in log if x.startswith("FUZZ") or "Error" in x))
        with open(f"fuzz_{i}.pickle", "rb") as f:
            theirs, more = pickle.load(f)
        tally.add(theirs)
        for k in hits:
            hits[k].update(more[k])
    print(f"FUZZ {' '.join(profiles)}, {tally}")
    for line in cover.table(hits):
        print(f"FUZZ fields, {line}")
    assert not tally.wrong, f"rerun with FUZZ_SEED, {tally.wrong[:20]}"
