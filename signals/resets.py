# SPDX-License-Identifier: Apache-2.0
"""tells how many requests each swd recording holds before a first reset of its line

python3 signals/resets.py dumps sigrok-test
"""

import pathlib
import sys

import choose
import judge
import records

for case in choose.cases(*sys.argv[1:3]):
    if case.kind == "swd":
        record = records.Record(pathlib.Path(sys.argv[1], case.path))
        levels = record.window(list(case.wires.values()), 2e-3, 2.0)
        at = {role: i for i, role in enumerate(case.wires)}
        said = [c for c, _ in judge.sigrok(levels, record.rate, judge.called("swd", at, {}), "swd=reset:read:write")]
        resets = said.count("reset")
        early = said.index("reset") if resets else len(said)
        print(f"{case.path}, {resets} resets, {len(said) - resets} requests, {early} of these before a first reset")
