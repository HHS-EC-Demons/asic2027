#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""picks protocols for check tight from a draw, and plays these on two chips from our source

usage choose.py list COUNT > board/tight.csv        each of so many protocols with a tight program on any side, if it runs at 400,000 bits/s or more
      choose.py half                                how many of these have programs on a chip with half a clock
      choose.py play PART PARTS SEED                one share, with a bench.py for each core
      choose.py table log ...                       what came out in all of these
"""

import collections
import csv
import multiprocessing
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..")
sys.path[:0] = [BOARD, os.path.join(BOARD, "..", "learn"), os.path.join(BOARD, "..", "tools")]
import checks                       # noqa: E402
import describe                     # noqa: E402
import pair                         # noqa: E402
import tight                        # noqa: E402
from lines import Limit             # noqa: E402
from tracks import run, summed      # noqa: E402

LEAST = 400000          # bits a second
CORES = int(os.environ.get("JOBS", os.cpu_count() or 4))


def made(text, side):
    """which kind of program our compiler has for one side, and a short sum of it"""
    for kind, tries in ("simple", (0,)), ("tight", describe.TRIES):
        try:
            _, prog, poly = describe.write(text, side, tries)
            return kind, summed(prog, poly)
        except Limit:
            pass
    return "stopped", ""


def sides(n):
    """a row for protocol n of our draw, or nothing for a slow one"""
    p = run.draw.draw(tight.SEED, n)
    if p["rate"] < LEAST:
        return None
    text = run.draw.text(p)
    (a, one), (b, two) = (made(text, side) for side in tight.SIDES)
    return tight.Known(n, re.search(r"(?m)^code +(\w+)", text)[1], p["rate"], a, b, f"{one}/{two}")


def choose(count):
    with multiprocessing.Pool(CORES) as pool:
        fast = [row for row in pool.imap(sides, range(count), 16) if row]
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(tight.Known._fields)
    out.writerows(row for row in fast if "tight" in row)
    kinds = collections.Counter("tight" if "tight" in row else "stopped" if "stopped" in row else "simple" for row in fast)
    some = collections.Counter(getattr(row, side) for row in fast for side in tight.SIDES if "tight" in row)
    print(f"{count:,} protocols of {tight.SEED}, {len(fast):,} at {LEAST:,} bits/s or more,", dict(kinds),
          "sides of tight ones", dict(some), file=sys.stderr)


def slower(n):
    """kinds of both programs on a chip at 30 mhz, where each bit has half as many clocks"""
    text = pair.scaled(run.draw.text(run.draw.draw(tight.SEED, n)), pair.KHZ[0] / 2)
    return [made(text, side)[0] for side in tight.SIDES]


def half():
    known = tight.rows(checks.asset("tight.csv").decode())
    with multiprocessing.Pool(CORES) as pool:
        got = pool.map(slower, known)
    was = [(getattr(row, side), now[i]) for row, now in zip(known.values(), got) for i, side in enumerate(tight.SIDES)]
    print(f"{sum('stopped' in now for now in got)} of {len(known)} protocols stop at 30 MHz,", dict(collections.Counter(was)))


def play(part, parts, seed):
    os.makedirs("logs", exist_ok=True)
    runs = [subprocess.Popen([sys.executable, "-B", f"{BOARD}/bench.py", "--board", "pair", "--model", f"{BOARD}/build/plain/plain", "quiet",
                              "--only", "tight", "--numbers", f"{(part - 1) * CORES + k + 1}/{parts * CORES}", "--seed", str(seed),
                              "--log", f"logs/tight{part}_{k}.log"], env=os.environ | {"KHZ": "60000"}, stdout=subprocess.PIPE, text=True)
            for k in range(CORES)]
    said = [one.communicate()[0] for one in runs]
    print(*("\n".join(some.splitlines()[-40:]) for some in said), sep="\n")
    return int(not all(re.search(r"(?m)^tight +passed", some) for some in said))


def table(names):
    """counts over all logs, and each side which went wrong"""
    count, rows = collections.Counter(), {}
    for name in names:
        with open(name) as f:
            for text in f:
                m = re.search(r"\[tight\] number (\d+) side (\w+) code (\w+) rate (\d+) verdict (\w+)(.*)", text)
                if m:
                    rows[int(m[1]), m[2]] = m[5]
                    count[m[3], m[2], m[5]] += 1
                    count.update(" ".join(seen) for seen in re.findall(r" (control|crowd) (\w+)", m[6]))
                    count.update({k: int(re.search(f" {k} ([0-9]+)", m[6])[1]) for k in ("exchanges", "words", "runs", "reads")})
                    if m[5] != "right":
                        print(text.strip()[:400])
    for what, n in sorted(count.items(), key=str):
        print(what if isinstance(what, str) else " ".join(what), f"{n:,}")
    known = tight.rows(checks.asset("tight.csv").decode())
    todo = {(n, side) for n, row in known.items() for side in tight.SIDES if getattr(row, side) == "tight"}
    print(f"{sum(v == 'right' for v in rows.values())} of {len(todo)} right, {len(todo - set(rows))} not played")
    return int(set(rows) != todo or set(rows.values()) != {"right"})


if __name__ == "__main__":
    what, *more = sys.argv[1:]
    if what == "list":
        choose(int(more[0]))
    elif what == "half":
        half()
    elif what == "play":
        sys.exit(play(*map(int, more)))
    else:
        sys.exit(table(more))
