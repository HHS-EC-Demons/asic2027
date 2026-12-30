#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, lets two strangers talk, learns their language from a recording, and puts what came out to an exam

usage run.py paper seed count [--part 1/8] [--out part.json]    without our chip, for quick tries
      run.py table part*.json
"""

import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "invented"), os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
import exam                         # noqa: E402
import talk                         # noqa: E402
from exam import ROLES              # noqa: E402
from lines import Limit             # noqa: E402
from sheet import Mistake           # noqa: E402

ORDER = "learned", "one side", "gave up", "wrong", "stopped"
LIMIT = 300             # seconds a learner may take


def limits(text):
    """what our compiler says to a description, nothing for a role it can write"""
    out = {}
    for role in ROLES:
        try:
            describe.write(text, role)
        except Limit as e:
            out[role] = str(e)
    return out


def learner(lines):
    """a process of its own gets a recording and nothing else, returns a description or a reason"""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, "learn.py"), f.name], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=LIMIT)
        except subprocess.TimeoutExpired:
            return None, f"no result after {LIMIT} seconds"
    if r.returncode:
        return None, r.stdout.strip("# \n") or "crash, " + r.stderr.strip().splitlines()[-1]
    return r.stdout, None


def paper(seed, i):
    """one protocol without our chip"""
    text = draw.text(draw.draw(seed, i))
    lines, side = talk.heard(text, f"{seed}/{i}")
    start = time.time()
    got, why = learner(lines)
    r = {"id": i, "text": text, "learned": got, "why": why, "seconds": round(time.time() - start, 1),
         "words": sum(len(x.split()) for x in lines), "lines": len(lines), "sides": {}, "stopped": limits(text)}
    if got:
        try:
            r["sides"] = exam.paper(text, got, side.scale, f"{seed}/{i}")
            for role, limit in limits(got).items():
                if role not in r["stopped"]:
                    r["sides"].setdefault(role, "our compiler stops, " + limit)
        except Mistake as e:
            r["sides"] = {role: f"nobody can read it, {e}" for role in ROLES}
    return r


def verdict(r):
    if not r["learned"]:
        return "gave up"
    wrong = set(r["sides"]) - set(r["stopped"])
    if r["stopped"]:
        return "stopped"
    return "learned" if not wrong else "one side" if len(wrong) == 1 else "wrong"


def kinds(text):
    """what a description uses, for our table"""
    said = {w[0]: w[1:] for w in (line.split() for line in text.splitlines()) if w}
    yield "code " + said["code"][0]
    yield f"{len(said['wires'])} wires"
    check = said["check"] if "check" in said else ["none"]
    fed = [x in check for x in ("refin", "refout")]
    yield "check " + check[0] + (" from its other end" if check[0] == "crc" and fed[0] != (said["order"][0] == "low") else "")
    if "reply" in said:
        last = [x.split("=", 1)[1] for x in said["reply"] if "*" in x and "=" in x]
        yield "answer with " + ("memory" if "memory" in " ".join(said["reply"]) else "words sent" if last else "no words")
    else:
        yield "one way"
    if "stuff" in said:
        yield "stuffing"
    if "parity" in said:
        yield "parity"


def tell(r):
    print(f"\n{verdict(r)} {r['id']}, {r['seconds']} s")
    if r["why"]:
        print("  " + r["why"])
    for role, why in r["sides"].items():
        print(f"  {role} {why}")
    for role, why in r["stopped"].items():
        print(f"  {role} stopped, {why}")
    print("  " + r["text"].rstrip().replace("\n", "\n  "))
    if r["learned"]:
        print("  learned\n  " + r["learned"].rstrip().replace("\n", "\n  "))


def play(a):
    part, parts = map(int, a.part.split("/"))
    todo = [int(i) for i in a.only.split(",")] if a.only else range(a.count)
    with ProcessPoolExecutor(a.runs or os.cpu_count()) as pool, open(a.out, "w") as f:
        for r in pool.map(paper, *zip(*[(a.seed, i) for i in todo[part - 1::parts]])):
            f.write(json.dumps({**r, "seed": a.seed}) + "\n")
            print(verdict(r), r["id"], flush=True)


def table(a):
    rows = []
    for name in a.parts:
        with open(name) as f:
            rows += [json.loads(line) for line in f]
    rows.sort(key=lambda r: r["id"])
    count = collections.defaultdict(collections.Counter)
    for r in rows:
        for k in ["all", *kinds(r["text"])]:
            count[k][verdict(r)] += 1
    print(f"seed {' and '.join(sorted({r['seed'] for r in rows}))}\n")
    print(f"| | {' | '.join(ORDER)} |\n|---{'|---' * len(ORDER)}|")
    for k in ["all"] + sorted(set(count) - {"all"}):
        print(f"| {k} | {' | '.join(str(count[k][v]) for v in ORDER)} |")
    slow = sorted((r["seconds"], r["id"]) for r in rows)
    print(f"\nlearner takes {slow[len(slow) // 2][0]} s in most cases and {slow[-1][0]} s at most, slow ones {slow[-12:]}")
    why = collections.Counter(r["why"] for r in rows if not r["learned"])
    why.update(f"{role} {x}" for r in rows for role, x in r["sides"].items())
    for text, n in why.most_common(40):
        print(f"{n:5} {text}")
    for v in ORDER[1:]:
        for r in rows:
            if verdict(r) == v:
                tell(r)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="act", required=True)
    one = sub.add_parser("paper")
    one.add_argument("seed")
    one.add_argument("count", type=int)
    one.add_argument("--part", default="1/1")
    one.add_argument("--out", default="part.json")
    one.add_argument("--only", help="numbers with commas between")
    one.add_argument("--runs", type=int, help="how many run side by side")
    two = sub.add_parser("table")
    two.add_argument("parts", nargs="+")
    a = p.parse_args()
    {"paper": play, "table": table}[a.act](a)


if __name__ == "__main__":
    main()
