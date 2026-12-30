#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""one table with each benchmark of our chip beside best numbers other designs publish

python3 bench/table.py rates.csv --run 123                             # prints our numbers beside best ones
python3 bench/table.py rates.csv --run 123 --into docs/benchmarks.md   # puts these on a page and all others in a csv beside it
"""

import argparse
import collections
import csv
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import asm  # noqa: E402

RATES = ("uart send,uart receive,uart on one clock,spi controller,spi target,dual spi,quad spi,i2c controller,i2c by its standard,"
         "i2c target,can,usb,ethernet,jtag host,jtag target,swd host,swd target,host link").split(",")
TIMES = "answer,first answer,aimed answer,output step,input step,reload,reload time".split(",")
SIZES = "programs at once,programs,middle program,largest program,program memory".split(",")
SHARES = "first run,last run,decoders,naming,hidden recordings,recordings,faults,clock".split(",")
LESS = TIMES + ["middle program", "largest program", "cells", "power"]              # a lower number is better
ORDER = RATES + TIMES + SIZES + SHARES + ["cells", "power"]
RUN = "https://github.com/HHS-EC-Demons/asic2027/actions/runs/"
NEITHER = "middle program", "largest program", "program memory"          # no number here is better than another


def rows(name):
    with open(os.path.join(HERE, name), newline="") as f:
        return list(csv.DictReader(f))


def value(r):
    """what to sort by, a number first, then a count of parts, then a board before a layout and a layout before simulation"""
    return *amount(r), ["simulation", "layout", "FPGA"].index(r["ran on"]) if r["ran on"] in ("layout", "FPGA") else 0


def amount(r):
    """last of two numbers, a share of parts, or a share of faults which make a difference"""
    n = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", r["number"])]
    if r["benchmark"] == "recordings" and " of " not in r["number"]:
        return 0, n[0]
    if " of " in r["number"]:
        same = re.findall(r"\b(\d+) (?:change|have|did|were|are)\b", r["counted"]) if r["benchmark"] == "faults" else []
        excused = sum(int(v) for v in same)
        return n[0] / max(1, n[1] - excused), n[1]
    return n[-1] * (1e-3 if r["number"].endswith("ps") else 1), 0


def best(some):
    some = [r for r in some if re.search(r"\d", r["number"])]
    if some and some[0]["benchmark"] in LESS:
        return min(some, key=lambda r: (value(r)[0], -value(r)[2]))
    return max(some, key=value, default=None)


def short(v, unit):
    return f"{round(v, 1) + 0:.1f}" if unit == "ns" else f"{v:.3g}" if v < 100 else f"{v:.0f}"


def ours(file, run):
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
        got, stop = None, ""
        for _, some in sorted(by.items(), key=lambda s: float(s[1][0]["number"] or 0)):
            bad = [r for r in some if r["passed"] != "1"]
            if bad:
                stop = f"{short(float(bad[0]['number'] or 0), unit)} {unit}, {plain(bad[0]['why'])}"
                break
            low, most = short(min(float(r["number"]) for r in some), unit), short(max(float(r["most"]) for r in some), unit)
            got = f"{low} to {most} {unit}" if unit in ("ns", "edges") and low != most else f"{low} {unit}"
        out.append({"benchmark": benchmark, "design": "asic2027", "number": got or "none", "counted": counted, "pads": pads,
                    "ran on": "simulation", "file": f"run {rs[0].get('run') or run}" if run else "", "why": stop,
                    "program": max((r.get("program") or "" for r in rs), key=len)})
    return out


def sizes():
    """instructions of each program"""
    folder = os.path.join(HERE, "..", "programs")
    n = []
    for name in sorted(n for n in os.listdir(folder) if n.endswith(".s")):
        with open(os.path.join(folder, name)) as f:
            n.append(len(asm.assemble(f.read(), name).code))
    return [{"benchmark": b, "design": "asic2027", "number": v, "counted": c, "ran on": "", "file": "programs"} for b, v, c in [
        ("programs", str(len(n)), "programs"),
        ("middle program", f"{statistics.median(n):g} instructions", "median of all programs"),
        ("largest program", f"{max(n)} instructions", "room is 512"),
        ("program memory", "512 instructions", "shared by 14 threads")]]


def link(r, repos):
    if r["file"].startswith("run "):
        return RUN + r["file"][4:]
    if r["design"] not in repos:
        return f"../{r['file']}" if r["file"] else ""
    d = repos[r["design"]]
    return f"https://github.com/{d['repository']}/blob/{d['commit']}/{r['file']}"


def plain(why):
    """a reason in words, since a failed test may only show a line of Python"""
    if why.startswith("queue"):
        return "no answer"
    return "wrong answer" if why.startswith("assert") else why


def grid(head, body):
    return ["| " + " | ".join(str(c) for c in r) + " |" for r in [head, ["---"] * len(head), *body]]


def ahead(b, us, top):
    we, they = value(us)[0], value(top)[0]
    return "same" if we == they else "ours" if (we > they) == (b not in LESS) else "theirs"


def tables(file, run):
    """lines of each table on our page by name, then a row of a csv for every number"""
    measured = [{**r, "slow": s} for r in ours(file, run) if not r["pads"] for s in [slow(r, ours(file, run))]]
    mine, field, parts = measured + sizes() + rows("known.csv"), rows("field.csv"), rows("parts.csv")
    repos, apart = {d["design"]: d for d in rows("designs.csv")}, {r["benchmark"]: r for r in rows("apart.csv")}
    lead, score, sources = [], collections.Counter(), []
    for b in ORDER:
        us, top = best([r for r in mine if r["benchmark"] == b]), best([r for r in field if r["benchmark"] == b])
        if b in NEITHER or not (us or top):
            continue
        number = us and (f"[{us['number']}]({link(us, repos)})" if us not in measured or us["file"] != f"run {run}" else us["number"])
        files = [f"[{os.path.basename(p)}](../{p})" for p in (us or {}).get("program", "").split()]
        of = us["counted"].partition(" by ")[0] + " by " if us else ""
        ways = [f"{r['counted'][len(of):]} with {r['number']}" for r in measured if r is not us and r["benchmark"] == b and r["counted"].startswith(of)]
        ways = [f"beside {' and '.join(ways)}"] * bool(ways)
        who, other = "", "none published"
        if top:
            if link(top, repos) not in sources:
                sources.append(link(top, repos))
            where = {"FPGA": " on an FPGA", "layout": " in a layout", "simulation": " in simulation"}.get(top["ran on"], "")
            other = f"{top['number']}, {top['counted']}, [{top['design']}][{sources.index(link(top, repos)) + 1}]{where}"
            who = "" if not us else "counted apart" if b in apart else ahead(b, us, top)
        score[who] += 1
        lead.append([b, ", ".join([number, us["counted"], *files, *ways]) if us else "not measured", other, who])
    count = (f"Ours is ahead in {score['ours']} benchmarks, another design is ahead in {score['theirs']}, {score['same']} are "
             f"level and {score['counted apart']} are counted apart."
             + f" Rates and times of ours come from [run {run}]({RUN}{run})." * bool(run))
    page = {
        "best": [count, "", *grid(["benchmark", "ours", "best of others", "ahead"], lead), "",
                 *(f"[{i}]: {at}" for i, at in enumerate(sources, 1))],
        "apart": grid(["benchmark", "ours", "best of others"], [[b, r["ours"], r["theirs"]] for b, r in apart.items()])}
    every = [[r["benchmark"], r["design"], r["number"], r["counted"], r["ran on"], r.get("program", ""), r.get("slow", ""),
              r.get("why", ""), r.get("link") or link(r, repos)] for r in mine + field + parts]
    return page, sorted(every, key=lambda r: ORDER.index(r[0]))


def slow(r, measured):
    """same benchmark with 10 ns more in each pad"""
    return next((q["number"] for q in measured if q["pads"] and (q["benchmark"], q["counted"]) == (r["benchmark"], r["counted"])), "")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rates")
    p.add_argument("--run", help="number of a run on GitHub which measured these rates")
    p.add_argument("--into", help="a page whose tables get these numbers, each between its own two marks")
    a = p.parse_args()
    made, every = tables(a.rates, a.run)
    if not a.into:
        for lines in made.values():
            print(*lines, "", sep="\n")
        return
    with open(a.into) as f:
        page = f.read()
    for name, lines in made.items():
        begin, end = f"<!-- {name} -->\n", f"<!-- end {name} -->"
        if begin not in page or end not in page:
            sys.exit(f"No place for {name} in {a.into}, add two lines {begin.strip()} and {end}")
        head, rest = page.split(begin)
        page = head + begin + "\n".join(lines) + "\n" + rest[rest.index(end):]
    with open(a.into, "w") as f:
        f.write(page)
    with open(os.path.splitext(a.into)[0] + ".csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["benchmark", "design", "number", "counted as", "ran on", "program", "with 10 ns more in each pad",
                    "first setting which fails", "link"])
        w.writerows(every)


if __name__ == "__main__":
    main()
