#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, writes a program for each role and plays both against bench.cpp

usage run.py play seed count [--part 1/8] [--out part.json]
      run.py table part*.json
seed is a word, or round and a number for a public random value of drand
"""

import argparse
import collections
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
from lines import Limit             # noqa: E402

ROLES = "controller", "device"
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"    # quicknet of drand
FIRST, EACH = 1692803367, 3         # when round 1 came out, and seconds between two rounds


def value(seed):
    """a seed in words, or what drand published in a round"""
    if not seed.startswith("round"):
        return seed
    no = int(seed[5:])
    due = FIRST + (no - 1) * EACH
    print(f"round {no} is due {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(due))} UTC", flush=True)
    time.sleep(max(0, due + 5 - time.time()))
    url = f"https://api.drand.sh/{CHAIN}/public/{no}"
    ask = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(ask, timeout=60) as r:
        got = json.load(r)
    print(json.dumps(got))
    return got["randomness"]


def frames(prog, poly):
    """what a host sends to load and start a program"""
    code = [h for w in prog.code for h in (w & 0xFFFF, w >> 16)]
    out = [[0x10, 0, *code]] + [[0x20, a, v] for a, v in prog.data.items()]
    return out + [[0xA0, 0, poly, 0], [0x60, 0]]


def task(seed, i):
    """text for bench.cpp, and what we know before it runs"""
    p = draw.draw(seed, i)
    text = draw.text(p)
    out = [f"task {i} {i + 1}", "sheet 0", text.rstrip(), "."]
    known = {"id": i, "text": text, "stopped": {}, "words": {}, "spoiled": {}}
    for k, role in enumerate(ROLES):
        q, way = draw.spoil(p, role, draw.Dice(f"{seed}/{i}/{role}"))
        known["spoiled"][role] = way
        try:
            _, prog, poly = describe.write(text, role)
        except Limit as e:
            known["stopped"][role] = str(e)
            continue
        known["words"][role] = len(prog.code)
        out += [f"control {k}", draw.text(q).rstrip(), ".", f"program {k}"]
        out += [" ".join(f"{x:x}" for x in f) for f in frames(prog, poly)] + ["."]
    return "\n".join(out) + "\n", known


def play(a):
    seed = value(a.seed)
    part, parts = map(int, a.part.split("/"))
    tasks, known = [], {}
    for i in range(part - 1, a.count, parts):
        t, k = task(seed, i)
        if a.fast and int(k["text"].split("rate")[1].split()[0]) < 400000:
            continue
        tasks.append(t)
        known[i] = k
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("".join(tasks))
        f.flush()
        n = a.runs or os.cpu_count()
        bench = os.path.join(HERE, "obj", "bench")
        runs = [subprocess.Popen([bench, f.name, str(k), str(n)], stdout=subprocess.PIPE, text=True) for k in range(n)]
        out = [r.communicate()[0] for r in runs]
    for line in "".join(out).splitlines():
        r = json.loads(line)
        known[r["id"]].update(r)
    bad = [r.returncode for r in runs if r.returncode]
    with open(a.out, "w") as f:
        for i in sorted(known):
            f.write(json.dumps({**known[i], "seed": seed}) + "\n")
    for i in sorted(known):
        if verdict(known[i]) == "wrong":
            tell(known[i])
    print(f"{len(known)} protocols of part {a.part} are in {a.out}")
    if bad:
        sys.exit(f"bench ended with {bad}, read its text above")


def verdict(r):
    """works, stopped or wrong"""
    for role in ROLES:
        if role in r["words"] and r.get(role, "nothing came back"):
            return "wrong"
    if r["stopped"]:
        return "stopped"
    return "works" if all(r[f"{role} control"] for role in ROLES) else "wrong"


def tell(r):
    """what happened to one protocol"""
    v = verdict(r)
    print(f"\n{v} {r['id']}")
    for role in ROLES:
        if role in r["stopped"]:
            print(f"  {role} stopped, {r['stopped'][role]}")
        elif r.get(role, "nothing came back"):
            print(f"  {role} wrong, {r.get(role, 'nothing came back')}")
        elif not r[f"{role} control"]:
            print(f"  {role} control with a wrong {r['spoiled'][role]} stayed unnoticed")
    if v == "wrong":
        print("  " + r["text"].rstrip().replace("\n", "\n  "))


def features(text):
    """what a description uses, for our table"""
    said = {w[0]: w[1:] for w in (line.split() for line in text.splitlines()) if w}
    rate = int(said["rate"][0])
    yield "code " + said["code"][0]
    yield "select " + said["select"][0] if "select" in said else "no select"
    yield f"{len(said['wires'])} wires"
    yield "both ways" + (", two data wires" if "back" in said["wires"] else ", one data wire") if "reply" in said else "one way"
    yield "check " + (said["check"][0] if "check" in said else "none")
    yield "parity" if "parity" in said else "no parity"
    if "stuff" in said:
        yield "stuffing after " + said["stuff"][0]
    yield "rate " + next(name for top, name in ((1e4, "1 to 10 k"), (1e5, "10 to 100 k"), (1e6, "0.1 to 1 M"), (1e9, "above 1 M")) if rate < top)


def outcome(r, role):
    """how one role of a protocol did, in a few words"""
    if role in r["stopped"]:
        return "stopped, " + r["stopped"][role]
    why = r.get(role, "nothing came back")
    return "wrong, " + why if why else "works"


def sheet(rows, name):
    """a line for each protocol, for people with a spreadsheet"""
    with open(name, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["number", "code", "wires", "rate", "verdict", "clocks"]
                     + [f"{role}{what}" for role in ROLES for what in ("", " words", " mistake", " noticed")])
        for r in rows:
            said = {w[0]: w[1:] for w in (line.split() for line in r["text"].splitlines()) if w}
            line = [r["id"], " ".join(said["code"]), " ".join(said["wires"]), said["rate"][0], verdict(r), r.get("clocks", 0)]
            for role in ROLES:
                runs = role in r["words"]
                line += [outcome(r, role), r["words"].get(role, ""), r["spoiled"][role] if runs else "",
                         ("yes" if r.get(f"{role} control") else "no") if runs else ""]
            out.writerow(line)


def table(a):
    rows = []
    for name in a.parts:
        with open(name) as f:
            rows += [json.loads(line) for line in f]
    rows.sort(key=lambda r: r["id"])
    if a.csv:
        sheet(rows, a.csv)
    count = collections.defaultdict(collections.Counter)
    order = ["works", "stopped", "wrong"]
    why = collections.Counter()
    for r in rows:
        v = verdict(r)
        count["all"][v] += 1
        for f in features(r["text"]):
            count[f][v] += 1
        if v == "stopped":
            why[sorted(r["stopped"].values())[0].split(",")[0]] += 1
    print(f"| | {' | '.join(order)} |\n|---|---|---|---|")
    for f in ["all"] + sorted(set(count) - {"all"}):
        print(f"| {f} | {' | '.join(str(count[f][v]) for v in order)} |")
    for role in ROLES:
        good = sum(role in r["words"] and not r.get(role, "nothing came back") for r in rows)
        print(f"\n{role} works in {good}, stopped in {sum(role in r['stopped'] for r in rows)}, "
              f"of {len(rows)}, largest program {max(r['words'].get(role, 0) for r in rows)} words", end="")
    print()
    noticed = sum(bool(r.get(f"{role} control")) for r in rows for role in r["words"])
    print(f"\ncontrols noticed {noticed} of {sum(len(r['words']) for r in rows)}")
    print(f"clocks {sum(r.get('clocks', 0) for r in rows)}")
    print("\nstopped by")
    for k, n in why.most_common():
        print(f"{n:5} {k}")
    for v in ("wrong", "stopped"):
        for r in rows:
            if verdict(r) == v:
                tell(r)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="act", required=True)
    one = sub.add_parser("play")
    one.add_argument("seed")
    one.add_argument("count", type=int)
    one.add_argument("--part", default="1/1")
    one.add_argument("--out", default="part.json")
    one.add_argument("--fast", action="store_true", help="fast protocols only")
    one.add_argument("--runs", type=int, help="how many run side by side")
    two = sub.add_parser("table")
    two.add_argument("parts", nargs="+")
    two.add_argument("--csv", help="also write a line for each protocol")
    a = p.parse_args()
    play(a) if a.act == "play" else table(a)


if __name__ == "__main__":
    main()
