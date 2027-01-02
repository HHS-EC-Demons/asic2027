#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""protocols where both sides need a tight program, as a list for two of our chips, `duo.py seed count ...`"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import draw
import run


def tight(task):
    seed, i = task
    text = draw.text(draw.draw(seed, i))
    if run.simple(text):
        return None
    try:
        for role in run.ROLES:
            run.describe.write(text, role)
    except run.Limit:
        return None
    return [f"{seed[:12]} {i}", text]


if __name__ == "__main__":
    tasks = [(seed, i) for seed, n in zip(sys.argv[1::2], sys.argv[2::2]) for i in range(int(n))]
    with ProcessPoolExecutor() as pool:
        print(json.dumps([x for x in pool.map(tight, tasks, chunksize=16) if x]))
