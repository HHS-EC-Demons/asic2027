#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds which changes of rtl break a proof, among those a list says were missed, or on lines you name

python3 breaks.py 3 10 quick.txt            # looks at part 3 of 10
python3 breaks.py core.v:404 thread.v:370   # looks at every change in these lines
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "test"))

import mutants  # noqa: E402


def look(site):
    name, line, what, *_ = site
    began = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        mutants.planted(tmp, site)
        shutil.copytree(HERE, f"{tmp}/formal")
        out = subprocess.run(["sby", "-f", "core.sby", "prove"], cwd=f"{tmp}/formal", capture_output=True, text=True).stdout
    lost = sorted({re.sub(r".*\d__", "", row[1]) for row in re.finditer(r"ssert failed in .*?(\w+)\)?\s*$", out, re.M)})
    why = re.findall(r"ERROR: (.*)", out) or [out[-100:]]
    found = "missed" if "DONE (PASS" in out else f"proof, {lost[0]}" if lost else f"stopped, {why[0].strip()}"
    return f"MUTANT {name}.v:{line}\t{what}\t{' '.join(found.split())}\t{time.time() - began:.0f} s"


if __name__ == "__main__":
    first, *todo = mutants.every()
    if ":" in sys.argv[1]:
        part, parts, todo = 0, 1, [s for s in todo if f"{s[0]}.v:{s[1]}" in sys.argv[1:]]
    else:
        part, parts, how = int(sys.argv[1]), int(sys.argv[2]), mutants.ends(sys.argv[3:])
        proved = re.findall(r"^\.\./src/(\w+)\.v$", (HERE / "core.sby").read_text(), re.M)
        todo = [s for s in todo if s[0] in proved and how.get((f"{s[0]}.v:{s[1]}", s[2])) == "missed"]
    if "\tmissed\t" not in look(first):
        sys.exit("a proof fails on rtl as it is, so fix that first")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for row in pool.map(look, todo[part::parts]):
            print(row, flush=True)
