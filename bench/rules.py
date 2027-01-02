# SPDX-License-Identifier: Apache-2.0
"""what each rule of guessing is worth, counted on chips which lack one rule each

python3 bench/rules.py take <rule>                  takes this rule out of src
python3 bench/rules.py names <part>/<parts> <csv>   plays hidden devices, needs signals/obj/play
python3 bench/rules.py table <folder>               one row for each chip
"""

import collections
import concurrent.futures
import csv
import os
import pathlib
import re
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent.parent
FIRST, COUNT = 10000, 24        # seeds of our first blind test, 864 cases

DIE = "(refute[t] & (others | lower))"
RULES = {
    "none": ("our chip",),
    "end": ("a false claim ends no copy", "family.v", DIE, "1'b0"),
    "stay": ("no copy stays if all fail", "family.v", DIE, "refute[t]"),
    "drop": ("a last copy keeps its pending pin change", "thread.v", "wire fell = live_on & ~solo;", "wire fell = 1'b0;"),
    "pins": ("copies with rivals drive pins", "core.v", "act = solo & (~taped | {N{t_live}});", "act = ~taped | {N{t_live}};"),
    "shared": ("copies with rivals write queues and memory", "core.v", "wire b_solo = ~t_solo & x_lone;", "wire b_solo = 1'b0;",
               "core.v", "y_push & t_solo &", "y_push &", "core.v", "y_pull & t_solo &", "y_pull &",
               "core.v", "~b_free & t_solo;", "~b_free;"),
}


def take(rule):
    if rule == "none":
        return
    _, *edits = RULES[rule]
    for file, was, now in zip(*[iter(edits)] * 3):
        path = HERE / "src" / file
        text = path.read_text()
        assert text.count(was) == 1, f"{file} holds `{was}` {text.count(was)} times"
        path.write_text(text.replace(was, now))


def verdict(job):
    """right, undecided or wrong, and an answer which names nothing counts as wrong"""
    import made
    try:
        return *job[1:], made.one(job)["verdict"]
    except (IndexError, KeyError, StopIteration, ValueError) as e:
        return *job[1:], f"wrong {type(e).__name__}"


def names(part, parts, out):
    sys.path.insert(0, str(HERE / "signals"))
    import replay
    import traffic
    args = types.SimpleNamespace(bauds="", gap=0, reader="nine", program=None, play=str(replay.HERE / "obj" / "play"),
                                 kept=str(replay.HERE / "obj" / "kept"), ms=40, long=1, most=-1)
    full = {kind: len(wires) == 4 for kind, wires in traffic.KINDS.items()}     # as in signals/made.py
    todo = [(args, kind, seed + full[kind] * noise * COUNT, late, noise) for late in (0, 1) for noise in (0, 1)
            for kind in traffic.KINDS for seed in range(FIRST, FIRST + COUNT)][part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(out, "w", newline="") as f:
        rows = csv.writer(f, lineterminator="\n")
        rows.writerow(["kind", "seed", "late", "noise", "verdict"])
        for row in pool.map(verdict, todo):
            rows.writerow(row)
            print(*row, flush=True)


def table(folder):
    print("| Chip | Devices named right | No name | Wrong name | Flash commands answered right | Unknown commands left alone |")
    print("|---|---|---|---|---|---|")
    for rule, (what, *_) in RULES.items():
        n = collections.Counter(row["verdict"].split()[0] for path in pathlib.Path(folder).glob(f"names_{rule}_*.csv")
                                for row in csv.DictReader(open(path)))
        flash = pathlib.Path(folder, f"flash_{rule}.txt")
        said = re.findall(r"(\d+) of (\d+)", flash.read_text()) if flash.exists() else []
        print("|", " | ".join([what, *(str(n[v]) if n else "no run" for v in ("right", "undecided", "wrong")),
                               *([f"{a} of {b}" for a, b in said] or ["no run", "no run"])]), "|")


if __name__ == "__main__":
    what, *more = sys.argv[1:]
    if what == "names":
        part, parts = map(int, more[0].split("/"))
        names(part, parts, more[1])
    else:
        {"take": take, "table": table}[what](*more)
