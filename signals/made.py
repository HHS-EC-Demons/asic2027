# SPDX-License-Identifier: Apache-2.0
"""plays made traffic of nine protocols into our Verilog and checks each name, from rest or mid traffic, on still or noisy free wires

python3 signals/made.py --part 1/8 --out made1.csv
python3 signals/made.py --table made*.csv --copy docs/signals/made_copy.csv
python3 signals/made.py --count 1 --ms 40 --reader nine --program programs/nine.s
python3 signals/made.py --kinds text,pairs       # a uart whose bytes may also fit upside down
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import random
import statistics

import numpy

import cases
import readers
import replay
import said
import traffic

LAG = 3             # ms a program may take for its last words


def heard(kind, parts, truth, answer, told, end):
    """whether a play told each word sent since a first told one, how many came before, and how many odd words a uart told first"""
    lists = [words[("mosi", "miso")[truth.index(next(t for t in truth if readers.same(t, answer)))]] if kind == "spi" else words
             for _, words in parts]
    sent = [w for words in lists for w in words]
    due = sum(len(words) for (t, _), words in zip(parts, lists) if t < end - 60000 * LAG)
    found = said.follow(told, sent, 8 if kind == "uart" else 0) if told else (0, 0)
    if not found:
        return "broken", "", ""
    skip, at = found
    return "whole" if at + len(told) - skip >= due else "stopped", at, skip


def one(job):
    args, kind, seed, late, noise = job
    if args.bauds:
        cases.BAUD[:] = map(int, args.bauds.split(","))
    if args.gap:
        cases.GAPS[:] = [(0, args.gap)]
    at, end, truth, how, parts = cases.case(kind, seed, late, noise, args.ms, args.long and seed % 2)
    what = cases.plain(kind)
    parts = [(t, said.words(what, sent)) for t, sent in parts]
    reader = readers.READERS[args.reader]
    sent = replay.frames(reader, args.program)
    if args.worn:
        r = random.Random(f"worn{kind}{seed}{late}{noise}")
        sent = f"20 0 {' '.join(f'{r.getrandbits(16):x}' for _ in range(512))}\n{sent}"
    words, _, _ = replay.play(args, sent, numpy.array(at, "u8"), end)
    answer, _ = reader.read([w for _, w in words])
    verdict = "undecided" if not answer else "right" if any(readers.same(t, answer) for t in truth) else "wrong"
    text = heard(what, parts, truth, answer, [w for _, w in words[2:]], end) if verdict == "right" and args.most < 0 else ("", "", "")
    free = "none" if len(traffic.KINDS[what]) == 4 else "noise" if noise else "still"
    named = truth[0].kind if kind == what else kind + " without rests" * ("'burst': 0" in how)
    return {"kind": named, "seed": seed, "start": "mid traffic" if late else "rest", "free": free,
            "verdict": verdict, "ms": round(words[1][0] / replay.CLK * 1e3, 3) if answer else "",
            "truth": readers.told(truth), "answer": readers.told([answer]) if answer else "",
            "text": text[0], "since": text[1], "odd": text[2], "how": how}


def texts(rows):
    """how often a play told each word after its first, and how often this first one was first of all"""
    whole = [r for r in rows if r["text"] == "whole"]
    return len(whole), sum(r["start"] == "rest" and int(r["since"]) == 0 for r in whole)


def table(rows, copy):
    """counts for each kind and start, then each case whose name differs from a list of our C copy"""
    by = collections.defaultdict(list)
    for r in rows:
        by[r["start"], r["free"], r["kind"]].append(r)
    lines = []
    for (start, free, kind), rs in by.items():
        n = collections.Counter(r["verdict"] for r in rs)
        ms = [float(r["ms"]) for r in rs if r["verdict"] == "right"]
        lines.append([kind, start, free, n["right"], n["undecided"], n["wrong"],
                      *([f"{f(ms):.2f} ms" for f in (statistics.median, max)] if ms else ["", ""]), *texts(rs)])
    n = collections.Counter(r["verdict"] for r in rows)
    lines.append(["all", "", "", n["right"], n["undecided"], n["wrong"], "", "", *texts(rows)])
    replay.grid(["traffic", "starts from", "free wires", "right", "no name", "wrong", "middle time", "longest time",
                 "every word", "since a first word"], lines)
    for r in rows:
        if r["text"] in ("broken", "stopped"):
            print(r["text"], *(r[k] for k in ("kind", "seed", "start", "free", "ms", "how")))
    if not copy:
        return
    key = "kind seed start free".split()
    was = {tuple(str(r[k]) for k in key): r for r in copy}
    both = apart = 0
    for r in rows:
        old = was.get(tuple(str(r[k]) for k in key))
        if not old:
            continue
        both += 1
        if old["answer"] != r["answer"] or r["answer"] and abs(float(old["ms"]) - float(r["ms"])) > .01:
            apart += 1
            print("differs", *(str(r[k]) for k in key), "| Verilog", r["answer"] or "no name", r["ms"],
                  "| C copy", old["answer"] or "no name", old["ms"])
    print(f"{both} of {len(rows)} cases also ran on our C copy, and {apart} of these differ")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--first", type=int, default=9000, help="first seed")
    p.add_argument("--count", type=int, default=24, help="seeds of each kind")
    p.add_argument("--ms", type=float, default=40, help="length of each wave")
    p.add_argument("--part", default="1/1")
    p.add_argument("--long", type=int, default=0, help="1 for long messages in every second case")
    p.add_argument("--worn", action="store_true", help="random bits in data memory first, as on a real chip after power on")
    p.add_argument("--most", type=int, default=-1, help="words until a play stops")
    p.add_argument("--kinds", default="", help="a few kinds with commas")
    p.add_argument("--bauds", default="", help="other rates of a uart with commas")
    p.add_argument("--gap", type=int, default=0, help="most bits between bytes of a uart")
    p.add_argument("--reader", default="nine", choices=readers.READERS)
    p.add_argument("--program", help="another program file which answers in this reader's words")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(replay.HERE / "obj" / "kept"), help="folder with output of earlier plays")
    p.add_argument("--out", default="made.csv")
    p.add_argument("--table", nargs="+", help="files of all parts, to print one table")
    p.add_argument("--copy", help="file with answers of our C copy to compare")
    args = p.parse_args()
    copy = list(csv.DictReader(open(args.copy))) if args.copy else []
    if args.table:
        return table(sorted((r for f in args.table for r in csv.DictReader(open(f))),
                            key=lambda r: (r["start"] != "rest", r["free"] != "still", r["kind"], int(r["seed"]))), copy)
    part, parts = map(int, args.part.split("/"))
    full = {kind: len(wires) == 4 for kind, wires in traffic.KINDS.items()}     # no free wire, so new seeds and no noise
    todo = [(args, kind, seed + full[cases.plain(kind)] * noise * args.count, late, noise) for late in (0, 1) for noise in (0, 1)
            for kind in (args.kinds.split(",") if args.kinds else traffic.KINDS)
            for seed in range(args.first, args.first + args.count)][part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out, "w", newline="") as f:
        rows = []
        for r in pool.map(one, todo):
            rows.append(r)
            if len(rows) == 1:
                file = csv.DictWriter(f, r, lineterminator="\n")
                file.writeheader()
            file.writerow(r)
            print(*r.values(), sep=", ", flush=True)
    if parts == 1:
        table(rows, copy)


if __name__ == "__main__":
    main()
