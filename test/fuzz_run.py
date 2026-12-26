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


def report(name, rtl, models, bad):
    print(f"FUZZ {name} differs {len(bad)} times")
    for x in bad[:12]:
        print(f"FUZZ    {x}")
    for w in sorted({x.split()[0] for x in bad} & set(OUT.values())):
        for who, seen in ("rtl", rtl), ("model", models[0]):
            rows = seen.trace.get(WIRE.get(w, 8 + int(w[-1])), [])
            print(f"FUZZ    {w} {who} {[(k - rtl.zero, v) for k, v in rows[:30]]}")


class Tally:
    def __init__(self):
        self.images = self.threads = 0
        self.count, self.time = Counter(), Counter()
        self.wrong = []

    def add(self, other):
        for k, v in vars(other).items():
            setattr(self, k, getattr(self, k) + v)

    def __str__(self):
        took = ", ".join(f"{k} {v:.0f} s" for k, v in self.time.items())
        return (f"{self.images} images, {self.threads} thread runs, {self.count['exact']} exact and "
                f"{self.count['loose']} loose results, {took}, {len(self.wrong)} differ")
