#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""counts languages which our chip learned on a real board, from raw logs in order of our visits, where a first verdict counts

python3 board/heard.py practice docs/bench/bench_acorn_20261231_045425.log
python3 board/heard.py round35297612 LOG LOG LOG --csv docs/heard.csv
python3 board/heard.py round35297612 LOG LOG LOG --against LOG LOG          # tells which verdicts differ, such as in simulation
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", d) for d in ("learn", "invented", "tools")]
import run                                                          # noqa: E402

ROW = re.compile(r"\[learn\] number (\d+) verdict (one side|gave up|\w+)(.*?) exchanges (\d+) changes (\d+) words (\d+)(?: digest (\w+))? "
                 r"seconds ([\d.]+)(?: why (.*))?$")


def rows(names):
    """a dict for each language with a verdict"""
    out = {}
    for visit, name in enumerate(names, 1):
        with open(name, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = ROW.search(line.rstrip())
                if m and int(m[1]) not in out:
                    told = dict(re.findall(r"(controller|device|control) (\w+)", m[3]))
                    out[int(m[1])] = {"id": int(m[1]), "verdict": m[2], "visit": visit, **told, "exchanges": int(m[4]), "changes": int(m[5]),
                                      "seconds": float(m[8]), "why": m[9] or ""}
    return out


def said(seed, n):
    return {w[0]: w[1:] for w in (line.split() for line in run.drawn(seed, n)["text"].splitlines()) if w}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("seed", help="practice, or round and a number of drand")
    p.add_argument("logs", nargs="+")
    p.add_argument("--csv", help="also write a line for each language")
    p.add_argument("--against", nargs="+", default=[], help="logs of languages from this same draw, played somewhere else")
    a = p.parse_args()
    found = rows(a.logs)
    seed = run.lottery.value(a.seed)
    lines = {n: said(seed, n) for n in sorted(found)}
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow("number code wires rate verdict controller device reason changed_copy exchanges level_changes seconds visit".split())
            for n, s in lines.items():
                r = found[n]
                out.writerow([n, " ".join(s["code"]), " ".join(s["wires"]), s["rate"][0], r["verdict"], r.get("controller", ""), r.get("device", ""),
                              r["why"], r.get("control", ""), r["exchanges"], r["changes"], r["seconds"], r["visit"]])
    count = collections.defaultdict(collections.Counter)
    for n, s in lines.items():
        for k in "all", s["code"][0], f"{len(s['wires'])} wire{'s' * (len(s['wires']) > 1)}", "answers" if "reply" in s else "no answers", \
                f"visit {found[n]['visit']}":
            count[k][found[n]["verdict"]] += 1
    print(f"| | languages | {' | '.join(run.ORDER)} |\n|---|---{'|---' * len(run.ORDER)}|")
    for k in ["all"] + sorted(set(count) - {"all"}):
        print(f"| {k} | {sum(count[k].values())} | {' | '.join(str(count[k][v]) for v in run.ORDER)} |")
    seen = collections.Counter(r["control"] for r in found.values() if "control" in r)
    print(f"\n{seen['noticed']} of {sum(seen.values())} changed copies noticed, {sum(r['exchanges'] for r in found.values())} exchanges, "
          f"{sum(r['changes'] for r in found.values())} level changes, {sum(r['seconds'] for r in found.values()):.0f} s")
    for n in lines:
        if found[n]["verdict"] != "learned":
            print(f"{n:4} {found[n]['verdict']:8} {' '.join(lines[n]['code'])}, {found[n]['why']}")
    if a.against:
        other = rows(a.against)
        both = sorted(set(found) & set(other))
        apart = [n for n in both if found[n]["verdict"] != other[n]["verdict"]]
        print(f"\n{len(both) - len(apart)} of {len(both)} languages which both played have one verdict")
        for n in apart:
            print(f"{n:4} {found[n]['verdict']}, there {other[n]['verdict']}, {found[n]['why'] or other[n]['why']}")


if __name__ == "__main__":
    main()
