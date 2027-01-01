#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""changes one symbol of our host port at a time and runs its proof, test/mutants.py lists these changes

python3 port.py    # needs sby
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "test")]

import mutants  # noqa: E402


def prove(site=None):
    """what our proof says about one change, or about no change"""
    with tempfile.TemporaryDirectory() as tmp:
        mutants.planted(tmp, site or ("host", 0, "", 0, 0, ""))
        os.mkdir(f"{tmp}/formal")
        for name in "host.sby", "host_props.svh":
            shutil.copy(HERE / name, f"{tmp}/formal")
        out = subprocess.run(["sby", "-f", "host.sby", "prove"], cwd=f"{tmp}/formal", capture_output=True, text=True).stdout
    if "DONE (PASS" in out:
        return "missed", ""
    names = sorted(set(re.findall(r"ssert failed in \S+ (\S+)", out)))
    return ("caught", " ".join(names)) if names else ("no build" if "ERROR" in out else "caught", "")


assert prove()[0] == "missed", "our proof has to pass without a change"
sites = [s for s in mutants.every() if s[0] == "host"]
count = {}
with ThreadPoolExecutor(os.cpu_count()) as pool:
    for (name, line, what, *_), (got, why) in zip(sites, pool.map(prove, sites)):
        count[got] = count.get(got, 0) + 1
        print(f"{got:8} {name}.v:{line} {what:50} {why}", flush=True)
print(f"PORT {len(sites)} changes,", ", ".join(f"{n} {got}" for got, n in count.items()))
