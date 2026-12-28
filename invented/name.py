#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""hides drawn protocols on four wires one by one, and our chip has to name each

usage name.py try one.txt two.txt ...
      name.py hide seed count [--each 4] [--part 1/8] [--out names.json]
      name.py table names*.json [--csv names.csv]
tools/which.py writes programs, each knows a few protocols, and a host loads one after another
each 4 hides every fourth protocol, while programs know all of these
try hides descriptions of your own, docs/describe.md tells how to write one
"""

import argparse
import collections
import csv
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from run import HERE, Limit, describe, draw, frames, value
import which


SAYS = {"all": "words from a first frame on", "next": "words from a next frame on", "no words": "no words to tell",
        "lost": "words lost", "none": "no name", "wrong": "wrong name", "no guess": "no guess"}


def library(texts, others=()):
    """all programs and sheets as bench.cpp reads these, and who has no guess

    no program knows any of others"""
    guesses, unknown, out = [], {}, []
    for i, text in enumerate(texts):
        try:
            guesses.append(which.Guess(text, i))
        except Limit as e:
            unknown[i] = text, str(e)
    for some in which.rounds(guesses):
        _, prog, poly = which.program(some)
        out.append("program " + " ".join(str(x) for x in (*which.patience(some), *(g.tag for g in some))))
        out += [" ".join(f"{x:x}" for x in f) for f in frames(prog, *poly)] + ["."]
    sheets = {g.tag: (g.frames, g.text) for g in guesses}
    sheets |= {len(texts) + i: (0, text) for i, text in enumerate(others)}
    for i, (needs, text) in sheets.items():
        out += [f"sheet {i} {needs}", text.rstrip(), "."]
    return "\n".join(out) + "\n", sheets, unknown


def search(name, i):
    """hides protocol i of a library file"""
    r = subprocess.run([os.path.join(HERE, "obj", "bench"), "search", name, str(i)], stdout=subprocess.PIPE, text=True)
    return json.loads(r.stdout) if not r.returncode else {"id": i, "result": f"bench ended with {r.returncode}"}


def own(a):
    try:
        texts = []
        for name in a.sheets:
            with open(name) as f:
                texts.append(f.read())
        text, sheets, unknown = library(texts)
    except (OSError, describe.Mistake) as e:
        sys.exit(f"cannot hide {name}, {e}")
    for i, (_, why) in unknown.items():
        print(f"{a.sheets[i]} has no guess, {why}")
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write(text)
        f.flush()
        for i in sheets:
            r = search(f.name, i)
            print(f"{a.sheets[i]} gets " + SAYS.get(r["result"], r["result"])
                  + (f", named after {r['named'] / 60000:.1f} ms" if r.get("named") else ""))


def hide(a):
    seed = value(a.seed)
    text, sheets, unknown = library([draw.text(draw.draw(seed, i)) for i in range(a.count)],
                                    [draw.text(draw.draw(f"{seed}/others", i)) for i in range(a.count // 10)])
    part, parts = map(int, a.part.split("/"))
    print(f"{a.count - len(unknown)} protocols of {a.count} in {text.count('program ')} programs", flush=True)
    todo = [i for i in sorted(sheets) if i % a.each == 0][part - 1::parts]
    todo.sort(key=lambda i: int(sheets[i][1].split("rate")[1].split()[0]))      # slow ones take longest
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f, open(a.out, "w") as out:
        f.write(text)
        f.flush()

        with ThreadPoolExecutor(a.runs or os.cpu_count()) as pool:
            for r in pool.map(lambda i: search(f.name, i), todo):
                needs, sheet = sheets[r["id"]]
                print(json.dumps(r), flush=True)
                out.write(json.dumps({**r, "seed": seed, "needs": needs, "text": sheet}) + "\n")
        for i in range(a.each * (part - 1), a.count, a.each * parts):
            if i in unknown:
                out.write(json.dumps({"id": i, "seed": seed, "result": "no guess", "why": unknown[i][1], "text": unknown[i][0]}) + "\n")


def table(a):
    rows = []
    for name in a.parts:
        with open(name) as f:
            rows += [json.loads(line) for line in f]
    rows.sort(key=lambda r: r["id"])
    ours = [r for r in rows if r.get("needs") != 0]
    others = [r for r in rows if r.get("needs") == 0]
    count = collections.defaultdict(collections.Counter)
    for r in ours:
        code = next(line.split()[1] for line in r["text"].splitlines() if line.startswith("code"))
        for k in ("all", code):
            count[k][r["result"]] += 1
    order = [*SAYS] + sorted({r["result"] for r in ours} - set(SAYS))
    print(f"| | {' | '.join(SAYS.get(v, v) for v in order)} |\n|{'---|' * (len(order) + 1)}")
    for k in ["all"] + sorted(set(count) - {"all"}):
        print(f"| {k} | {' | '.join(str(count[k][v]) for v in order)} |")
    print(f"\nof {len(others)} protocols which no program knows, {sum(r['result'] != 'none' for r in others)} got a name")
    named = sorted(r["named"] / 60e6 for r in ours if r.get("name", -1) == r["id"])
    if named:
        print(f"at 60 MHz half of all names came within {named[len(named) // 2]:.2f} s, and all within {named[-1]:.1f} s")
    print(f"clocks {sum(r.get('clocks', 0) for r in rows)}")
    for r in rows:
        if r["result"] not in ("all", "next", "no words", "no guess") and not (r["result"] == "none" and r.get("needs") == 0):
            print(f"\n{r['id']} {SAYS.get(r['result'], r['result'])}\n  " + r["text"].rstrip().replace("\n", "\n  "))
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["number", "drawn", "result", "named as", "programs", "clocks until a name", "frames", "words", "why"])
            for r in rows:
                out.writerow([r["id"], "yes" if r.get("needs", 1) else "no", SAYS.get(r["result"], r["result"]),
                              r["name"] if r.get("name", -1) >= 0 else "",
                              *(r.get(k, "") for k in ("programs", "named", "frames", "words", "why"))])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="act", required=True)
    mine = sub.add_parser("try")
    mine.add_argument("sheets", nargs="+")
    one = sub.add_parser("hide")
    one.add_argument("seed")
    one.add_argument("count", type=int)
    one.add_argument("--each", type=int, default=1, help="hide one of so many")
    one.add_argument("--part", default="1/1")
    one.add_argument("--out", default="names.json")
    one.add_argument("--runs", type=int, help="how many run side by side")
    two = sub.add_parser("table")
    two.add_argument("parts", nargs="+")
    two.add_argument("--csv", help="also write a line for each protocol")
    a = p.parse_args()
    {"try": own, "hide": hide, "table": table}[a.act](a)


if __name__ == "__main__":
    main()
