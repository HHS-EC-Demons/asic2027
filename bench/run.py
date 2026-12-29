#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""runs every rate test, then prints one table beside numbers other designs publish"""

import argparse
import csv
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, "..", "test")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jobs", type=int, default=os.cpu_count(), help="simulators at once")
    p.add_argument("--part", default="0/1", help="which share of all tests, such as 2/8")
    p.add_argument("--only", default="", help="benchmarks with commas between")
    p.add_argument("--out", default=os.path.join(HERE, "rates.csv"))
    p.add_argument("--table", action="store_true", help="print a table at once from --out")
    p.add_argument("--run", default="", help="number of a run on GitHub, for links")
    a = p.parse_args()
    if not a.table:
        rates(a)
    if a.part == "0/1":
        sys.exit(subprocess.call([sys.executable, os.path.join(HERE, "table.py"), a.out, "--run", a.run]))


def rates(a):
    part, parts = [int(v) for v in a.part.split("/")]
    subprocess.check_call(["make", "models"], cwd=TEST, env=dict(os.environ, PWD=os.path.abspath(TEST)))
    running = []
    for j in range(a.jobs):
        out = f"{os.path.abspath(a.out)}.{j}"
        env = dict(os.environ, PWD=os.path.abspath(TEST), PYTHONPATH=HERE, BENCH_OUT=out, BENCH_ONLY=a.only,
                   BENCH_PART=f"{part + j * parts}/{parts * a.jobs}")
        log = open(out + ".log", "w")
        running.append((out, log, subprocess.Popen(
            ["make", "COCOTB_TEST_MODULES=rates", f"SIM_BUILD=sim_build/bench{j}",
             f"COCOTB_RESULTS_FILE=sim_build/bench{j}/results.xml"], cwd=TEST, env=env, stdout=log, stderr=log)))
    rows, head = [], None
    for out, log, task in running:
        task.wait()                     # a failed test is a result, so an exit code means nothing
        log.close()
        if not os.path.exists(out):
            with open(out + ".log") as f:
                print(*f.readlines()[-30:], sep="")
            sys.exit("No test ran, see lines above and fix them first")
        with open(out, newline="") as f:
            head, *more = csv.reader(f)
        rows += more
    with open(a.out, "w", newline="") as f:
        csv.writer(f).writerows([head] + rows)
    print(f"{len(rows)} tests in {a.out}")


if __name__ == "__main__":
    main()
