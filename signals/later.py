# SPDX-License-Identifier: Apache-2.0
"""lets traffic go on where a case of 40 ms had no name, to see when a name comes and if this name is right

python3 signals/later.py docs/signals/blind.csv --part 1/8 --out later1.csv
python3 signals/later.py --table later*.csv
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import random

import numpy

import made
import readers
import replay

FIRST, MS = 40, (100, 200, 400, 800)    # each case plays for longer until a name comes
once = made.spare


def longer(kind, seed, late, noise, ms):
    """levels of a case whose first 40 ms stay alike, and then more of its traffic and of its noise"""
    name = f"{kind}{seed}flow"
    r = random.Random(name)
    short, where, *_ = made.stream(kind, r, FIRST, seed % 2)
    wave, *_ = made.stream(kind, random.Random(name), ms, seed % 2)
    start = r.uniform(0, 5e6) + 9e5 if late else 0

    def spare(r, end):
        more = random.Random()
        more.setstate(r.getstate())
        what, out = once(r, short.t)
        return once(more, end) if what in ("slow", "noise") else (what, out)

    made.spare = spare
    at, end, _ = made.levels(wave, where, r, start, noise)
    made.spare = once
    return at, end


def one(job):
    args, row = job
    kind, seed = {"ethernet": "eth"}.get(row["kind"], row["kind"]), int(row["seed"])
    late, noise = row["start"] != "rest", row["free"] == "noise"
    first, stop, truth, *_ = made.case(kind, seed, late, noise, FIRST, seed % 2)
    first = [e for e in first if e[0] < stop]          # noise ends a little later than traffic
    out = {k: row[k] for k in ("kind", "seed", "start", "free")}
    reader = readers.READERS["nine"]
    for ms in MS:
        at, end = longer(kind, seed, late, noise, ms)
        assert at[:len(first)] == first, f"{out} did not start as before"
        words, _, _ = replay.play(args, replay.frames(reader, None), numpy.array(at, "u8"), end)
        answer, _ = reader.read([w for _, w in words])
        if answer:
            verdict = "right" if any(replay.same(t, answer) for t in truth) else "wrong"
            return out | {"verdict": verdict, "ms": round(words[1][0] / replay.CLK * 1e3, 1),
                          "truth": replay.told(truth), "answer": replay.told([answer])}
    return out | {"verdict": "undecided", "ms": MS[-1], "truth": replay.told(truth), "answer": ""}


def table(rows):
    for kind in [*dict.fromkeys(r["kind"] for r in rows), ""]:
        mine = [r for r in rows if kind in ("", r["kind"])]
        n = collections.Counter(r["verdict"] for r in mine)
        ms = sorted(float(r["ms"]) for r in mine if r["verdict"] == "right") or [0]
        print("LATER", kind or "all", len(mine), n["right"], n["wrong"], n["undecided"], "from", ms[0], "to", ms[-1], "ms")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", nargs="?", help="cases with a verdict each")
    p.add_argument("--part", default="1/1")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(replay.HERE / "obj" / "kept"), help="folder with output of earlier plays")
    p.add_argument("--out", default="later.csv")
    p.add_argument("--table", nargs="+", help="files of all parts, to print one table")
    args = p.parse_args()
    if args.table:
        return table([r for f in args.table for r in csv.DictReader(open(f))])
    part, parts = map(int, args.part.split("/"))
    todo = [(args, r) for r in csv.DictReader(open(args.file)) if r["verdict"] == "undecided"][part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out, "w", newline="") as f:
        file = csv.DictWriter(f, "kind seed start free verdict ms truth answer".split(), lineterminator="\n")
        file.writeheader()
        for r in pool.map(one, todo):
            file.writerow(r)
            print(*r.values(), sep=", ", flush=True)


if __name__ == "__main__":
    main()
