#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""one table with each benchmark of our chip beside best numbers other designs publish

python3 bench/table.py rates.csv           # our numbers beside best ones
python3 bench/table.py rates.csv --all     # every number of every design with its link
"""

import collections
import csv
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import asm  # noqa: E402

MORE = "uart send,uart receive,spi controller,spi target,quad spi,i2c controller,i2c target,can,usb,ethernet," \
       "jtag host,jtag target,swd host,swd target,host link,programs,program memory,first run,last run,naming," \
       "recordings,faults,clock".split(",")
LESS = "answer,output step,input step,reload,cells,power".split(",")
ORDER = MORE[:15] + LESS[:4] + ["programs", "middle program", "largest program", "program memory"] + MORE[17:] + LESS[4:]
SCALE = {"Mbaud": 1, "MHz": 1, "Mbit/s": 1, "ns": 1, "ps": 1e-3, "mW": 1}


def rows(name):
    with open(os.path.join(HERE, name), newline="") as f:
        return list(csv.DictReader(f))


def value(number, benchmark):
    """what to sort by, a share of parts, or last of two numbers"""
    n = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", number)]
    if " of " in number:
        return n[0] / n[1]
    return n[-1] * SCALE.get(number.split()[-1], 1)


def short(v):
    return f"{v:.3g}" if v < 100 else f"{v:.0f}"


def ours(file):
    """fastest setting which passes every try and has no failure below, or least and most of a time"""
    tries = collections.defaultdict(list)
    with open(file, newline="") as f:
        for r in csv.DictReader(f):
            tries[r["benchmark"], r["counted"], r["unit"], int(r["pads"])].append(r)
    out = []
    for (benchmark, counted, unit, pads), rs in tries.items():
        by = collections.defaultdict(list)
        for r in rs:
            by[r["setting"]].append(r)
        timed = unit in ("ns", "edges")
        best, stop = None, ""
        for setting, some in sorted(by.items(), key=lambda s: float(s[1][0]["number"] or 0)):
            if not all(r["passed"] == "1" for r in some):
                stop = next(r["why"] for r in some if r["passed"] != "1")
                break
            low, most = min(float(r["number"]) for r in some), max(float(r["most"]) for r in some)
            best = f"{short(low)} to {short(most)} {unit}" if timed and short(low) != short(most) else f"{short(low)} {unit}"
        also = f" with {pads} ns more in each pad" if pads else ""
        out.append({"benchmark": benchmark, "design": "asic2027", "number": best or "none", "counted": counted + also,
                    "ran on": "simulation", "file": "", "why": stop})
    return out


def sizes():
    """instructions of each program"""
    folder = os.path.join(HERE, "..", "programs")
    n = []
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name)) as f:
            n.append(len(asm.assemble(f.read(), name).code))
    return [{"benchmark": b, "design": "asic2027", "number": v, "counted": c, "ran on": "", "file": "programs"} for b, v, c in [
        ("programs", str(len(n)), "programs"),
        ("middle program", f"{statistics.median(n):g} instructions", "median of all programs"),
        ("largest program", f"{max(n)} instructions", "room is 512"),
        ("program memory", "512 instructions", "shared by 14 threads")]]


def main():
    mine = ours(sys.argv[1]) + sizes() + rows("known.csv")
    repos = {d["design"]: d for d in rows("designs.csv")}
    field = rows("field.csv")
    if "--all" in sys.argv:
        for r in sorted(field, key=lambda r: ORDER.index(r["benchmark"])):
            d = repos[r["design"]]
            link = f"https://github.com/{d['repository']}/blob/{d['commit']}/{r['file']}"
            print(f"| {r['benchmark']} | {r['design']} | [{r['number']}]({link}) | {r['counted']} | {r['ran on']} |")
        return
    print("| benchmark | ours | counted as | best of others | design | counted as | ran on |")
    print("|---|---|---|---|---|---|---|")
    for b in ORDER:
        theirs = [r for r in field if r["benchmark"] == b and re.search(r"\d", r["number"])]
        if b in MORE + LESS:
            theirs.sort(key=lambda r: value(r["number"], b), reverse=b in MORE)
        top = theirs[0] if theirs else {"number": "none published", "design": "", "counted": "", "ran on": ""}
        for i, r in enumerate(r for r in mine if r["benchmark"] == b):
            right = [top[k] for k in ("number", "design", "counted", "ran on")] if not i else [""] * 4
            print("| " + " | ".join([b if not i else "", r["number"], r["counted"], *right]) + " |")
    with open(os.path.join(HERE, "table.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["benchmark", "design", "number", "counted", "ran on", "link"])
        for r in mine:
            w.writerow([r["benchmark"], r["design"], r["number"], r["counted"], r["ran on"], r["file"]])
        for r in field:
            d = repos[r["design"]]
            w.writerow([r["benchmark"], r["design"], r["number"], r["counted"], r["ran on"],
                        f"https://github.com/{d['repository']}/blob/{d['commit']}/{r['file']}"])
        for r in rows("parts.csv"):
            w.writerow([r["benchmark"], r["design"], r["number"], r["counted"], r["ran on"], r["link"]])


if __name__ == "__main__":
    main()
