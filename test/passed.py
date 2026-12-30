#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""counts different tests which passed in runs of test.yaml, needs gh with any login

usage passed.py run [run ...]
a test which plays in two files counts for each of these, and a failed one counts once a later run passes
"""

import concurrent.futures
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from claims import ask, tasks       # noqa: E402

RESULT = re.compile(r"\*\* (test.*?)\s+(PASS|FAIL|SKIP)\s+[\d.]+")


def results(task):
    """each test of one file and how it ended"""
    file = task["name"][len("test ("):-1]
    return [((file, name), end) for name, end in RESULT.findall(ask(f"jobs/{task['id']}/logs"))]


def main():
    passed, failed = set(), set()
    for run in sys.argv[1:]:
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            ends = [e for some in pool.map(results, [t for t in tasks(run) if t["name"].startswith("test (")]) for e in some]
        good, bad = ({test for test, end in ends if end == how} for how in ("PASS", "FAIL"))
        print(f"run {run} passes {len(good)} tests of {len({file for file, _ in good})} files, {len(good - passed)} of these new, and fails {len(bad)}")
        passed |= good
        failed = (failed - good) | bad
    print(f"{len(passed)} different tests of {len({file for file, _ in passed})} files passed, and {len(failed)} fail in their last run")
    for file, name in sorted(failed):
        print(f"  {name} of {file}")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
