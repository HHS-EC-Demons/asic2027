#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""compares how late bursts started in a simulation with what tools/pace.py says without a run

PACE=yes make COCOTB_TEST_MODULES=test_swd && python3 paced.py starts.txt          # add FULL=yes and full for a full chip
python3 paced.py log.txt [full]                                                    # judges a log of an earlier run anew
"""

import os
import re
import sys
from collections import Counter
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))

import asm  # noqa: E402
import pace  # noqa: E402

HALT = 3 << 30


def programs(lines):
    """for each text of program memory where threads started, and for each burst its latest start, most threads by then and its latest
    start without clocks in which a host took a turn"""
    held, code, starts = {}, None, set()
    for line in lines:
        kind, *rest = line.split()
        if kind == "TEXT":          # as this script prints these
            code = tuple(int(rest[0][i:i + 8], 16) for i in range(0, len(rest[0]), 8))
            held[code] = {int(pc) for pc in rest[1].split(",")}, {}
        elif kind == "SEEN":
            for row in rest:
                pc, clocks, threads, *ours = map(int, row.split(","))
                held[code][1][pc] = clocks, threads, *(ours or [clocks])
        elif kind == "reset":
            starts = set()
        elif kind == "code":        # threads of an older text may still run
            code = tuple(HALT if "x" in w else int(w, 16) for w in rest)
            held.setdefault(code, (set(), {}))[0].update(starts)
        elif kind == "start":
            starts.add(int(rest[0]))
            held[code][0].add(int(rest[0]))
        else:
            pc, clocks, threads, *ours = map(int, rest)
            seen = held[code][1]
            old = seen.get(pc, (0, 0, 0))
            seen[pc] = *max(old[:2], (clocks, threads)), max(old[2], *(ours or [clocks]))
    return held


WORDS = "equal", "below", "beside a host", "in step", "beside a fork", "open", "not followed", "unknown", "above"


def judge(code, starts, seen, full):
    """yields each burst seen, with a word on how its latest start compares

    n threads which never rest take n turns, as free slots of a full chip do. Threads which rest and wake in step may each go
    before ours whenever ours is ready, and a fork takes every other clock while it copies. Clocks in which a host took a turn
    are no part of our count."""
    prog = SimpleNamespace(code=code, lines=[(i, "") for i in range(len(code))])
    bounds = {}

    def bound(turn, lead=2):
        if (turn, lead) not in bounds:
            p = pace.Pace(prog, turn, sorted(starts), lead=lead)
            bounds[turn, lead] = p.slowest(), p.notes
        return bounds[turn, lead]
    for pc, (clocks, threads, ours) in sorted(seen.items()):
        n = asm.SLOTS if full else threads
        one, notes = bound(max(pace.ALONE, n), 2 + (n > pace.ALONE))
        if pc not in one:
            yield pc, clocks, None, "not followed" if notes else "unknown"
        elif clocks <= one[pc][0]:
            yield pc, clocks, one[pc], "equal" if clocks == one[pc][0] else "below"
        elif ours <= one[pc][0]:
            yield pc, clocks, one[pc], "beside a host"
        elif one[pc][4] or notes:
            yield pc, clocks, one[pc], "open"
        elif ours <= bound(n + 2)[0][pc][0]:
            yield pc, clocks, one[pc], "in step"
        elif any(asm_forks(w) for w in code) and ours <= bound(2 * n + 2)[0][pc][0]:
            yield pc, clocks, one[pc], "beside a fork"
        else:
            yield pc, clocks, bound(n + 2)[0][pc], "above"


def asm_forks(w):
    return w >> 30 == 3 and w >> 26 & 15 in (1, 7)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage paced.py starts.txt [full]")
    with open(sys.argv[1]) as f:
        lines = [re.sub(r"^\ufeff?20\S+Z ", "", line) for line in f]
    again = any(line.startswith("TEXT ") for line in lines)
    held = programs(line for line in lines if not again or line.startswith(("TEXT ", "SEEN ")))
    count, bad = Counter(), 0
    for code, (starts, seen) in held.items():
        if not again:
            print("TEXT", "".join(f"{w:08x}" for w in code), ",".join(map(str, sorted(starts))))
            print("SEEN", *(",".join(map(str, (pc, *row))) for pc, row in sorted(seen.items())))
        for pc, clocks, bound, word in judge(code, starts, seen, sys.argv[2:] == ["full"]):
            count[word] += 1
            if word in ("above", "unknown"):
                bad += 1
                print(f"PACE burst {pc} of {len(code)} words started {clocks} clocks after an event, "
                      f"{f'bound {bound[0]} by path {bound[2]}' if bound else 'no path leads there'}")
    print(f"PACE {len(held)} programs, {sum(count.values())} bursts, " +
          ", ".join(f"{count[k]} {k}" for k in WORDS))
    if bad:
        sys.exit("a start came later than tools/pace.py says")


if __name__ == "__main__":
    main()
