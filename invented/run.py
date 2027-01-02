#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, writes a program for each role and plays both against bench.cpp

usage run.py try mine.txt
      run.py play seed count [--part 1/8] [--out part.json]
      run.py again
      run.py due round123, and run.py wait round123
      run.py table part*.json [--csv results.csv]
try plays a description of your own, docs/describe.md tells how to write one
seed is a word, or round and a number for a public random value of drand
again plays each protocol of again.txt, a seed and a number or a file, which our compiler or our judge once got wrong
due ends with an error if a round of drand is out already or takes longer than a run on GitHub may wait, and wait waits for it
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
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import describe                     # noqa: E402
import draw                         # noqa: E402
from lines import Limit             # noqa: E402

ROLES = "controller", "device"
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"    # quicknet of drand
FIRST, EACH = 1692803367, 3         # when round 1 came out, and seconds between two rounds
# each level change strays as far as it may, half of all plays have words with most level changes, and a host at a quarter of our clock
# takes turns at memory where our program waits for it
HARD = {"WORST": "1", "BUSY": "1", "PORT": "4", "TURNS": "36"}


def due(seed):
    """when a round of drand comes out"""
    at = FIRST + (int(seed[5:]) - 1) * EACH
    print(f"{seed} is due {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(at))} UTC", flush=True)
    return at


def value(seed):
    """a seed in words, or what drand published in a round"""
    if not seed.startswith("round"):
        return seed
    time.sleep(max(0, due(seed) + 5 - time.time()))
    no = int(seed[5:])
    got = subprocess.run(["curl", "-sSf", "--retry", "9", "--retry-all-errors", f"https://api.drand.sh/{CHAIN}/public/{no}"],
                         stdout=subprocess.PIPE, text=True, check=True).stdout
    print(got)
    return json.loads(got)["randomness"]


def frames(prog, *polys):
    """what a host sends to load and start a program"""
    code = [h for w in prog.code for h in (w & 0xFFFF, w >> 16)]
    out = [[0x10, 0, *code]] + [[0x20, a, v] for a, v in prog.data.items()]
    return out + [[0xA0, 0] + [h for p in polys for h in (p, 0)], [0x60, 0]]


def bench(i, text, wrong, **env):
    """plays one protocol, `wrong` holds a copy with a planted mistake for each role"""
    out = [f"task {i} {i + 1}", "sheet 0", text.rstrip(), "."]
    known = {"id": i, "text": text, "stopped": {}, "words": {}}
    for k, role in enumerate(ROLES):
        try:
            _, prog, poly = describe.write(text, role)
        except Limit as e:
            known["stopped"][role] = str(e)
            continue
        known["words"][role] = len(prog.code)
        if role in wrong:
            out += [f"control {k}", wrong[role].rstrip(), "."]
        out += [f"program {k}"] + [" ".join(f"{x:x}" for x in f) for f in frames(prog, poly)] + ["."]
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(out) + "\n")
        f.flush()
        r = subprocess.run([os.path.join(HERE, "obj", "bench"), f.name, "0", "1"], stdout=subprocess.PIPE, text=True,
                           env={**os.environ, **env})
    if r.returncode:
        return {**known, **{role: f"bench ended with {r.returncode}" for role in known["words"]}}
    return {**known, **json.loads(r.stdout)}


def simple(text):
    """whether our compiler needs no tight program for it"""
    try:
        return all(describe.write(text, role, (0,)) for role in ROLES)
    except Limit:
        return False


def drawn(seed, i, fast=False, tight=False, twice=False):
    """a protocol from its number to its result, or None if a try leaves it out"""
    p = draw.draw(seed, i)
    if fast and p["rate"] < 400000 or tight and simple(draw.text(p)):
        return None
    wrong = {role: draw.spoil(p, role, draw.Dice(f"{seed}/{i}/{role}")) for role in ROLES}
    r = bench(i, draw.text(p), {role: draw.text(q) for role, (q, _) in wrong.items()})
    if twice:
        hard = bench(i, draw.text(p), {}, **HARD)
        r.update({role: r[role] or hard[role] and "in a hard play " + hard[role] for role in r["words"]},
                 clocks=r.get("clocks", 0) + hard.get("clocks", 0), turns=hard.get("turns", 0))
    return {**r, "spoiled": {role: way for role, (_, way) in wrong.items()}}


def early(a):
    """a draw counts only if all else was fixed before its number was out"""
    if not a.seed.startswith("round"):
        print(f"{a.seed} is a word of ours, so this is practice")
    elif not 600 < due(a.seed) - time.time() < 5 * 3600:
        sys.exit("take a round which comes out in 10 minutes to 5 hours")


def own(a):
    try:
        with open(a.sheet) as f:
            r = bench(0, f.read(), {})
    except (OSError, describe.Mistake) as e:
        sys.exit(f"cannot play {a.sheet}, {e}")
    for role in ROLES:
        print(f"{role} {outcome(r, role)}" + (f", {r['words'][role]} program words" if role in r["words"] else ""))


def play(a):
    if a.worst:
        os.environ["WORST"] = "1"
    seed = value(a.seed)
    part, parts = map(int, a.part.split("/"))
    known = []
    some = [int(i) for i in a.only.split(",")] if a.only else range(a.count)
    todo = sorted(some[part - 1::parts], key=lambda i: draw.draw(seed, i)["rate"])      # slow ones take longest
    with ThreadPoolExecutor(a.runs or os.cpu_count()) as pool:
        for r in pool.map(lambda i: drawn(seed, i, a.fast, a.tight, a.twice), todo):
            if not r:
                continue
            known.append(r)
            if verdict(r) == "wrong":
                tell(r)
            else:
                print(verdict(r), r["id"])
    with open(a.out, "w") as f:
        f.writelines(json.dumps({**r, "seed": seed}) + "\n" for r in known)
    print(f"{len(known)} protocols of part {a.part} are in {a.out}")


def again(a):
    with open(os.path.join(HERE, "again.txt")) as f:
        todo = [line.split() for line in f if not line.startswith("#")]

    def once(name):
        if len(name) > 1:
            return drawn(name[0], int(name[1]), twice=True)
        with open(os.path.join(HERE, name[0])) as f:        # a description in a file, and both roles have to work
            text = f.read()
        r, hard = bench(0, text, {}), bench(0, text, {}, **HARD)
        return {**r, **{role: outcome(r, role) != "works" and outcome(r, role) or hard[role] for role in ROLES}}

    bad = not todo
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for name, r in zip(todo, pool.map(once, todo)):
            did = verdict(r) if len(name) > 1 else "wrong" if any(r[role] for role in ROLES) else "works"
            print(did, *name, flush=True)
            if did == "wrong":
                tell(r)
                bad = True
    sys.exit(bad)


def verdict(r):
    """works, stopped or wrong"""
    for role in r["words"]:
        if r.get(role, "nothing came back") or not r[f"{role} control"]:
            return "wrong"
    return "stopped" if r["stopped"] else "works"


def tell(r):
    """what happened to one protocol"""
    v = verdict(r)
    print(f"\n{v} {r['id']} {r.get('seed', '')}".rstrip())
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
    seeds = {r["seed"] for r in rows}
    print(f"seed {' and '.join(sorted(seeds))}\n")
    count = collections.defaultdict(collections.Counter)
    order = ["works", "stopped", "wrong"]
    why = collections.Counter()
    for r in rows:
        v = verdict(r)
        count["all"][v] += 1
        for f in [*features(r["text"]), *([f"seed {r['seed']}"] if len(seeds) > 1 else [])]:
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
    mine = sub.add_parser("try")
    mine.add_argument("sheet")
    one = sub.add_parser("play")
    one.add_argument("seed")
    one.add_argument("count", type=int)
    one.add_argument("--part", default="1/1")
    one.add_argument("--out", default="part.json")
    one.add_argument("--fast", action="store_true", help="fast protocols only")
    one.add_argument("--tight", action="store_true", help="only protocols where a simpler program stops")
    one.add_argument("--worst", action="store_true", help="each level change strays as far as it may")
    one.add_argument("--twice", action="store_true", help="plays once more, as --worst does and beside a host which slows our program down")
    one.add_argument("--only", help="numbers with commas between")
    one.add_argument("--runs", type=int, help="how many run side by side")
    sub.add_parser("again")
    sub.add_parser("due").add_argument("seed")
    sub.add_parser("wait").add_argument("seed")
    two = sub.add_parser("table")
    two.add_argument("parts", nargs="+")
    two.add_argument("--csv", help="also write a line for each protocol")
    a = p.parse_args()
    {"try": own, "play": play, "again": again, "due": early, "wait": lambda a: value(a.seed), "table": table}[a.act](a)


if __name__ == "__main__":
    main()
