# SPDX-License-Identifier: Apache-2.0
"""plays all 1,000 protocols of check pair on two chips from our source, with same script and same serial timing as a board

usage thousand.py PART PARTS SEED plays one share with a process for each core and leaves its logs in logs
usage thousand.py look plays one protocol, so a compiler learns which branches count
usage thousand.py pace writes all programs and tells how long this computer needed
usage thousand.py table pair.csv log ... writes verdicts of all logs, and compares these with verdicts we had before
"""

import collections
import csv
import os
import random
import re
import subprocess
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..")
sys.path.insert(0, BOARD)
import checks  # noqa: E402
import pair  # noqa: E402

CORES = os.cpu_count() or 4


def bench(numbers, seed, name):
    """bench.py on some protocols"""
    return subprocess.Popen([sys.executable, "-B", f"{BOARD}/bench.py", "--board", "pair", "--model", f"{BOARD}/build/plain/plain", "quiet",
                             "--only", "pair", "--numbers", ",".join(map(str, numbers)), "--seed", str(seed), "--log", name],
                            env=os.environ | {"KHZ": "60000"}, stdout=subprocess.PIPE, text=True)


def shares(n):
    """numbers in n shares which take about as long as each other"""
    text, took, out = pair.protocols(checks.asset("invented/draw.py"))[0], [0.0] * n, [[] for _ in range(n)]
    for seconds, i in sorted(((pair.TURNS * pair.seconds(pair.Sheet(text(i))) / 2 + 0.015, i) for i in range(1000)), reverse=True):
        k = took.index(min(took))
        out[k].append(i)
        took[k] += seconds
    return [sorted(some) for some in out]


def play(part, parts, seed):
    os.makedirs("logs", exist_ok=True)
    mine = shares(parts * CORES)[(part - 1) * CORES:part * CORES]
    runs = [bench(some, seed, f"logs/part{part}_{k}.log") for k, some in enumerate(mine)]
    for run in runs:
        print("\n".join(run.communicate()[0].splitlines()[-24:]), flush=True)
    return max(run.returncode for run in runs)


def pace():
    """time for both programs of each protocol on this computer"""
    text, begin, stopped = pair.protocols(checks.asset("invented/draw.py"))[0], time.time(), 0
    nobody = types.SimpleNamespace(port=types.SimpleNamespace(gap=0.05), sides=(None, None))
    for i in range(1000):
        try:
            pair.Talk(nobody, text(i), random.Random(i), i % 2)
        except pair.Limit:
            stopped += 1
    print(f"{time.time() - begin:.1f} s for 1,000 protocols, {stopped} stopped")


def table(path, names):
    """a row for each protocol, and all which differ from rows we had"""
    was, rows, tail, took, seen = pair.rows(checks.asset("pair.csv").decode()), {}, [], 0.0, collections.Counter()
    for name in names:
        with open(name) as f:
            for line in f:
                m = re.match(r" *[\d.]+ \[pair\] (\d+) (\w+) (works|wrong|stopped) exchanges \d+ words \d+ driven apart (\d) "
                             r"levels (\w+) noticed (\d) of (\d) programs (\w+)", line)
                if m:
                    n, code, verdict, apart, levels, noticed, planted, programs = m.groups()
                    why = line.split(" because ", 1)[1].strip() if verdict == pair.STOPPED else ""
                    rows[int(n)] = pair.Row(n, code, verdict, levels, programs.replace("none", ""), why)
                    seen.update(noticed=int(noticed), planted=int(planted), apart=int(apart))
                    if "wrong" in (verdict, levels) or apart == "1" or noticed != planted:
                        tail.append(line.strip()[:600])
                elif m := re.search(r"these protocols took ([\d.]+) s", line):
                    took += float(m[1])
                elif " damaged, " in line:
                    seen.update({"damaged": 1, "wrong words": "wrong word" in line, "and then right": line.strip().endswith("and then right")})
                if " stayed unnoticed, " in line or " damaged, " in line and ("wrong word" in line or not line.strip().endswith("right")):
                    tail.append(line.strip()[:600])
    with open(path, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(pair.Row._fields)
        out.writerows(rows[n] for n in sorted(rows))
    count = collections.Counter((r.code, r.verdict, r.levels) for r in rows.values())
    print(len(rows), "protocols", *(f"{code} {verdict}, levels {levels}, {n}" for (code, verdict, levels), n in sorted(count.items())), sep="\n")
    print(*tail, sep="\n")
    print(dict(seen), f"and {took / 60:.2f} minutes on clocks of a board, without time a computer beside it needs")
    other = [n for n in rows if n in was and was[n] != rows[n]]
    print(len(was), "verdicts we had,", len(other), "other ones now", *other[:40])
    return int(len(rows) != 1000 or bool(was and other))


def main():
    what, *more = sys.argv[1:]
    if what == "look":
        run = bench([952, 294], 1, f"{BOARD}/build/plain/look.log")
        print(run.communicate()[0])
        return run.returncode not in (0, 1)
    if what == "pace":
        return pace()
    return table(more[0], more[1:]) if what == "table" else play(int(what), *map(int, more))


if __name__ == "__main__":
    sys.exit(main())
