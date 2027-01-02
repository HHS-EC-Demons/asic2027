#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws protocols, lets two strangers talk, learns their language from a recording, and puts what came out to an exam

usage run.py play seed count [--part 1/8] [--out part.json]     our Verilog listens and takes an exam, needs learn/build.sh
      run.py paper seed count [--part 1/8] [--out part.json]    a model listens and an exam is on paper, for quick tries
      run.py table part*.json [--csv learned.csv]
seed is a word, or several with commas between, or round and a number for a public random value of drand
"""

import argparse
import collections
import csv
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "invented"), os.path.join(HERE, "..", "tools")]
import asm                          # noqa: E402
import describe                     # noqa: E402
import draw                         # noqa: E402
import exam                         # noqa: E402
import talk                         # noqa: E402
from bits import Wrong              # noqa: E402
from lines import Limit             # noqa: E402
from ours import ROLES, limits, tries       # noqa: E402
from sheet import Mistake, Sheet    # noqa: E402

rules = importlib.util.spec_from_file_location("lottery", os.path.join(HERE, "..", "invented", "run.py"))
lottery = importlib.util.module_from_spec(rules)        # how a host loads programs, and rounds of drand
rules.loader.exec_module(lottery)

ORDER = "learned", "one side", "gave up", "wrong", "broken", "stopped"
CONTROLS = "another protocol", "a changed detail", "swapped wires"
LIMIT = 300             # seconds a learner may take
LONG = 5 * 1800         # seconds one run of our Verilog may take
DUE = 9 * 1800          # seconds a part of a draw may take


class Broken(Exception):
    """a fault of our own scripts, so this protocol counts as not learned"""


def fault(e):
    return str(e) if isinstance(e, Broken) else f"{type(e).__name__}, {e}"


# ---- processes ----
def bench(what, job):
    """runs our Verilog, returns what it prints on both channels"""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(job) + "\n")
        f.flush()
        try:
            r = subprocess.run([os.path.join(HERE, "obj", "bench"), what, f.name], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, timeout=LONG)
        except subprocess.TimeoutExpired:
            raise Broken(f"bench {what} took more than {LONG} seconds") from None
    if r.returncode:
        raise Broken(f"bench {what} ended with {r.returncode}, {r.stderr.strip()[-200:]}")
    return r.stdout, r.stderr


def learner(lines):
    """a process of its own gets a recording and nothing else, returns a description or a reason"""
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(lines) + "\n")
        f.flush()
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, "learn.py"), f.name], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=LIMIT)
        except subprocess.TimeoutExpired:
            raise Broken(f"our learner took more than {LIMIT} seconds") from None
    if not r.returncode:
        return r.stdout, None
    why = r.stdout.strip("# \n")
    if not why:
        raise Broken(f"our learner ended with {r.returncode}, {r.stderr.strip()[-200:]}")
    return None, why


# ---- what goes into a job ----
def loads(prog, *polys):
    return ["load " + " ".join(f"{x:x}" for x in f) for f in lottery.frames(prog, *polys)]


def program(text, role):
    """frames which load a program for one role"""
    _, prog, poly = describe.write(text, role, tries())
    return loads(prog, poly)


def recorded(side, name):
    """words our chip heard of a talk, and clocks this took"""
    first, changes = talk.moves(side)
    begin, end = talk.span(side, name)
    with open(os.path.join(HERE, "ear.s")) as f:
        ear = loads(asm.assemble(f.read()))
    out, clocks = bench("hear", [f"levels {first}", f"begin {begin}", f"end {end}", *ear, *(f"edge {at} {v}" for at, v in changes)])
    return out.splitlines(), int(clocks)


# ---- one protocol ----
def drawn(seed, i):
    """a row of our table before anything happens"""
    return {"id": i, "seed": seed, "text": draw.text(draw.draw(seed, i)), "scale": 1, "exchanges": 0, "clocks": 0, "stopped": {}, "sides": {},
            "controls": {}, "learned": None, "why": None, "broken": None, "seconds": 0, "words": 0, "lines": 0, "first": []}


def heard(r, paper):
    """from a drawn protocol to a learned description"""
    name = f"{r['seed']}/{r['id']}"
    side = talk.Side(r["text"], name)
    side.all()
    r.update(scale=side.scale, exchanges=len(side.ends), stopped=limits(r["text"]))
    lines, r["clocks"] = (talk.record(side, name), 0) if paper else recorded(side, name)
    r.update(words=sum(len(x.split()) for x in lines), lines=len(lines), first=lines[0].split()[:16] if lines else [])
    start = time.time()
    r["learned"], r["why"] = learner(lines)
    r["seconds"] = round(time.time() - start, 1)


def on_paper(r):
    try:
        out = exam.paper(r["text"], r["learned"], r["scale"], f"{r['seed']}/{r['id']}")
        for role, limit in limits(r["learned"]).items():
            out.setdefault(role, "our compiler stops, " + limit)
    except Mistake as e:
        out = {role: f"nobody can read it, {e}" for role in ROLES}
    r["sides"] = {role: why for role, why in out.items() if role not in r["stopped"]}


def examined(r, role, others):
    """what goes wrong if our chip takes one side, nothing if all is well, clocks this took, and what each control gets"""
    name = f"{r['seed']}/{r['id']}"
    try:
        pair = exam.Pair(Sheet(r["text"]), Sheet(r["learned"]), r["scale"])
        job = exam.script(pair, role, name) + ["sheet " + line for line in r["text"].splitlines()]
        load = program(r["learned"], role)
    except Wrong as e:
        return f"without a run, {e}", 0, {}
    except Limit as e:
        return f"our compiler stops, {e}", 0, {}
    except Mistake as e:
        return f"nobody can read it, {e}", 0, {}

    def run(load):
        got = json.loads(bench("exam", job + load)[0])
        return got["why"], got["clocks"]

    why, clocks = run(load)
    seen = {}
    if not why:
        other = next((x for x in others if fits(x)), None)
        for control, text in zip(CONTROLS, (other, changed(r["learned"], name), swapped(r["learned"], name))):
            if text:
                seen[control], more = run(program(text, role))
                clocks += more
    return why, clocks, seen


# ---- controls, each has to fail ----
def fits(text):
    """can our compiler write both roles"""
    try:
        return not limits(text)
    except Mistake:
        return False


def swapped(text, name):
    """a copy with two wires swapped, or nothing for a single wire"""
    wires = re.search(r"wires +(.*)", text)
    row = wires[1].split()
    if len(row) == 1:
        return None
    a, b = random.Random(f"{name}/wires").sample(range(len(row)), 2)
    row[a], row[b] = row[b], row[a]
    out = text[:wires.start(1)] + " ".join(row) + text[wires.end(1):]
    return out if fits(out) else None


def changed(text, name):
    """a copy with one detail changed which both roles depend on, or nothing"""
    rnd, ways = random.Random(f"{name}/detail"), []
    turn = {"high": "low", "low": "high", "odd": "even", "even": "odd", "rise": "fall", "fall": "rise", "0": "1", "1": "0"}

    def put(m, new, k=1):
        ways.append(text[:m.start(k)] + str(new) + text[m.end(k):])

    for m in re.finditer(r"fix[1-9]\d*:(\d+)=(\d+)", text):         # fix0 may stand behind a frame, where nobody looks
        put(m, int(m[2]) ^ 1 << rnd.randrange(int(m[1])), 2)
    m = re.search(r"^check +(crc|sum|xor) (\d+)(.*)", text, re.M)
    if m:
        bit = 1 << rnd.randrange(int(m[2]))
        x = re.search(r" xor (\w+)", m[3])
        put(m, m[3].replace(x[0], f" xor {int(x[1], 0) ^ bit:#x}") if x else f"{m[3]} xor {bit:#x}", 3)
        x = re.search(r" poly (\w+)", m[3])
        if x:
            put(m, m[3].replace(x[0], f" poly {int(x[1], 0) ^ 2:#x}"), 3)
    for pattern in r"^parity +(\w+)", r"^lead +[01]+([01])$", r"^code +(?:flip|manchester|biphase) (\w+)":
        m = re.search(pattern, text, re.M)
        if m:
            put(m, turn[m[1]])
    if re.search(r"^code +(uart|plain|flip)", text, re.M):
        m = re.search(r"^rate +(\d+)", text, re.M)
        put(m, int(int(m[1]) * rnd.choice((0.8, 1.25))))
    rnd.shuffle(ways)
    m = re.search(r"^order +(\w+)", text, re.M)
    put(m, turn[m[1]])                  # may fit both ways, so this one comes last
    return next((x for x in ways if fits(x)), None)


# ---- all protocols ----
def todo(a, seed):
    """numbers of one part, slow ones first"""
    some = [int(i) for i in a.only.split(",")] if a.only else range(a.count)
    rate = {i: draw.draw(seed, i)["rate"] for i in some}
    part, parts = map(int, a.part.split("/"))
    mine = sorted((i for i in some if rate[i] >= a.least), key=lambda i: rate[i])[part - 1::parts]
    return [i for i in mine if tight(draw.text(draw.draw(seed, i)))] if a.tight else mine


def tight(text):
    """whether our compiler has programs for both sides, and a simple one for one side at most"""
    return fits(text) and not lottery.simple(text)


def play(a):
    os.environ.update({"PINS": "1"} if a.pins else {}, **({"TIGHT": "1"} if a.tight else {}))
    rows = [r for word in a.seed.split(",") for r in round_of(a, lottery.value(word))]
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(collections.Counter(map(verdict, rows)), flush=True)
    os._exit(0)                         # a task which never ends would hold us here


def ended(tasks, due):
    """each task with its result or a fault of ours, one which takes too long is a fault as well"""
    left = dict(tasks)
    try:
        for f in as_completed(tasks, timeout=max(0, due - time.time())):
            who, e = left.pop(f), f.exception()
            yield who, None if e else f.result(), fault(e) if e else None
    except Late:
        for who in left.values():
            yield who, None, "no result in time"


def round_of(a, seed):
    """all protocols of one seed which belong to our part"""
    numbers, due = todo(a, seed), time.time() + DUE
    rows = {i: drawn(seed, i) for i in numbers}
    pool = ThreadPoolExecutor(a.runs or os.cpu_count())
    for r, _, broken in ended({pool.submit(heard, r, a.act == "paper"): r for r in rows.values()}, due):
        r["broken"] = broken
        print("heard", r["id"], broken or r["why"] or "", flush=True)
    good = [i for i in numbers if rows[i]["learned"] and not rows[i]["broken"]]
    tasks = {}
    for k, i in enumerate(good):
        if a.act == "paper":
            tasks[pool.submit(on_paper, rows[i])] = rows[i], None
            continue
        others = [rows[j]["learned"] for j in good[k + 1:] + good[:k]]
        for role in ROLES:
            if role not in rows[i]["stopped"]:
                tasks[pool.submit(examined, rows[i], role, others)] = rows[i], role
    for (r, role), got, broken in ended(tasks, due):
        if broken:
            r["broken"] = broken
            print("broken", r["id"], role, broken, flush=True)
        elif role:
            why, clocks, seen = got
            r["clocks"] += clocks
            if why:
                r["sides"][role] = why
            else:
                r["controls"][role] = seen
            print("examined", r["id"], role, why, flush=True)
    pool.shutdown(wait=False, cancel_futures=True)
    return [rows[i] for i in sorted(rows)]


def verdict(r):
    if r.get("broken"):
        return "broken"
    if not r["learned"]:
        return "gave up"
    if r["stopped"]:
        return "stopped"
    return ("learned", "one side", "wrong")[len(r["sides"])]


def kinds(text):
    """what a description uses, for our table"""
    said = {w[0]: w[1:] for w in (line.split() for line in text.splitlines()) if w}
    yield "code " + said["code"][0]
    yield f"{len(said['wires'])} wires" if len(said["wires"]) > 1 else "1 wire"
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
    print(f"\n{verdict(r)} {r['id']} of {r['seed']}, {r['seconds']} s")
    if r.get("broken") or r["why"]:
        print("  " + (r.get("broken") or r["why"]))
    for role, why in r["sides"].items():
        print(f"  {role} {why}")
    for role, why in r["stopped"].items():
        print(f"  {role} stopped, {why}")
    print("  " + r["text"].rstrip().replace("\n", "\n  "))
    if r["learned"]:
        print("  learned\n  " + r["learned"].rstrip().replace("\n", "\n  "))


def sheet(rows, name):
    """a line for each protocol, for people with a spreadsheet"""
    with open(name, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["number", "code", "wires", "rate", "verdict", *ROLES, "reason", "seconds", "clocks", "controls noticed", "learned"])
        for r in rows:
            said = {w[0]: w[1:] for w in (line.split() for line in r["text"].splitlines()) if w}
            seen = [why for side in r["controls"].values() for why in side.values()]
            sides = ["" if verdict(r) in ("broken", "gave up") else "stopped" if role in r["stopped"] else "wrong" if role in r["sides"] else "works"
                     for role in ROLES]
            why = r.get("broken") or r["why"] or "; ".join(f"{role} {x}" for role, x in [*r["stopped"].items(), *r["sides"].items()])
            out.writerow([r["id"], " ".join(said["code"]), " ".join(said["wires"]), said["rate"][0], verdict(r), *sides, why, r["seconds"],
                          r["clocks"], f"{sum(map(bool, seen))} of {len(seen)}",
                          " | ".join(" ".join(x.split()) for x in (r["learned"] or "").splitlines())])


def table(a):
    rows = []
    for name in a.parts:
        with open(name) as f:
            rows += [json.loads(line) for line in f]
    rows.sort(key=lambda r: (r["seed"], r["id"]))
    if a.csv:
        sheet(rows, a.csv)
    count = collections.defaultdict(collections.Counter)
    for r in rows:
        for k in ["all", *kinds(r["text"])]:
            count[k][verdict(r)] += 1
    print(f"seed {' and '.join(sorted({r['seed'] for r in rows}))}\n")
    print(f"| | protocols | {' | '.join(ORDER)} |\n|---|---{'|---' * len(ORDER)}|")
    for k in ["all"] + sorted(set(count) - {"all"}):
        print(f"| {k} | {sum(count[k].values())} | {' | '.join(str(count[k][v]) for v in ORDER)} |")
    for name in CONTROLS:
        seen = [side[name] for r in rows for side in r["controls"].values() if name in side]
        if seen:
            print(f"\ncontrol with {name} noticed {sum(map(bool, seen))} of {len(seen)}", end="")
    slow = sorted((r["seconds"], r["seed"], r["id"]) for r in rows)
    print(f"\n\nclocks {sum(r['clocks'] for r in rows)}")
    print(f"learner takes {slow[len(slow) // 2][0]} s in most cases and {slow[-1][0]} s at most, slow ones {slow[-12:]}\n")
    why = collections.Counter(r.get("broken") or r["why"] for r in rows if r.get("broken") or not r["learned"])
    why.update(f"{role} {re.sub(r'-?[0-9.]+[0-9]', 'n', x)}" for r in rows for role, x in r["sides"].items())
    for text, n in why.most_common(40):
        print(f"{n:5} {text}")
    for r in rows:
        for role, side in r["controls"].items():
            for name, x in side.items():
                if not x:
                    print(f"\ncontrol with {name} stayed unnoticed for {role} of {r['id']}")
    for v in ORDER[1:]:
        for r in rows:
            if verdict(r) == v:
                tell(r)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="act", required=True)
    for name in "play", "paper":
        one = sub.add_parser(name)
        one.add_argument("seed")
        one.add_argument("count", type=int)
        one.add_argument("--part", default="1/1")
        one.add_argument("--out", default="part.json")
        one.add_argument("--only", help="numbers with commas between")
        one.add_argument("--least", type=int, default=0, help="leaves out slower rates")
        one.add_argument("--tight", action="store_true", help="only languages where a simple program stops, and our chip plays tight ones")
        one.add_argument("--pins", action="store_true", help="each edge comes to our chip up to one clock early or late")
        one.add_argument("--runs", type=int, help="how many run side by side")
    two = sub.add_parser("table")
    two.add_argument("parts", nargs="+")
    two.add_argument("--csv", help="also write a line for each protocol")
    a = p.parse_args()
    (table if a.act == "table" else play)(a)


if __name__ == "__main__":
    main()
