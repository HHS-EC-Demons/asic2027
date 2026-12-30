#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""compares how late bursts started in a simulation with what tools/pace.py says without a run

PACE=yes make COCOTB_TEST_MODULES=test_swd && python3 paced.py starts.txt          # add FULL=yes and full for a full chip
"""

import os
import sys
from collections import Counter
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))

import asm  # noqa: E402
import pace  # noqa: E402

HALT = 3 << 30


def programs(lines):
    """for each text of program memory where threads started, and for each burst its latest start and most threads by then"""
    held, code, starts = {}, None, set()
    for line in lines:
        kind, *rest = line.split()
        if kind == "reset":
            starts = set()
        elif kind == "code":        # threads of an older text may still run
            code = tuple(HALT if "x" in w else int(w, 16) for w in rest)
            held.setdefault(code, (set(), {}))[0].update(starts)
        elif kind == "start":
            starts.add(int(rest[0]))
            held[code][0].add(int(rest[0]))
        else:
            pc, clocks, threads = map(int, rest[:3])
            seen = held[code][1]
            seen[pc] = max(seen.get(pc, (0, 0)), (clocks, threads))
    return held


def judge(code, starts, seen, full):
    """yields each burst seen, with a word on how its latest start compares"""
    prog = SimpleNamespace(code=code, lines=[(i, "") for i in range(len(code))])
    bounds = {}
    for pc, (clocks, threads) in sorted(seen.items()):
        turn = pace.BUSY if full else max(3, threads)
        for t in turn, 2 * turn:    # a fork takes every other clock while it copies
            if t not in bounds:
                p = pace.Pace(prog, t, sorted(starts))
                bounds[t] = p.slowest(), p.notes
        (one, notes), (two, _) = bounds[turn], bounds[2 * turn]
        if pc not in one:
            yield pc, clocks, None, "not followed" if notes else "unknown"
        elif clocks <= one[pc][0]:
            yield pc, clocks, one[pc], "equal" if clocks == one[pc][0] else "below"
        elif one[pc][4] or notes:
            yield pc, clocks, one[pc], "open"
        elif any(asm_forks(w) for w in code) and clocks <= two[pc][0]:
            yield pc, clocks, one[pc], "beside a fork"
        else:
            yield pc, clocks, one[pc], "above"


def asm_forks(w):
    return w >> 30 == 3 and w >> 26 & 15 in (1, 7)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage paced.py starts.txt [full]")
    with open(sys.argv[1]) as f:
        held = programs(f)
    count, bad = Counter(), 0
    for code, (starts, seen) in held.items():
        for pc, clocks, bound, word in judge(code, starts, seen, sys.argv[2:] == ["full"]):
            count[word] += 1
            if word in ("above", "unknown"):
                bad += 1
                print(f"PACE burst {pc} of {len(code)} words started {clocks} clocks after an event, "
                      f"{f'bound {bound[0]} by path {bound[2]}' if bound else 'no path leads there'}")
    print(f"PACE {len(held)} programs, {sum(count.values())} bursts, " +
          ", ".join(f"{count[k]} {k}" for k in ("equal", "below", "open", "beside a fork", "not followed", "unknown", "above")))
    if not count or bad:
        sys.exit("a start came later than tools/pace.py says" if bad else "no burst was seen")


if __name__ == "__main__":
    main()
