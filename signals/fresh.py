# SPDX-License-Identifier: Apache-2.0
"""recordings of other people which nobody here has played before

python3 signals/fresh.py look list.csv --out names.csv      # names and rates in each file, plays nothing
python3 signals/fresh.py solve kinds.csv --out truth.csv    # wires and rate by sigrok decoders, plays nothing
"""

import argparse
import concurrent.futures
import csv
import hashlib
import os
import pathlib
import sys
import time
import urllib.parse
import urllib.request

import numpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import causes  # noqa: E402
import choose  # noqa: E402
import judge  # noqa: E402
import records  # noqa: E402
import replay  # noqa: E402
import solve  # noqa: E402

MOST = 200000           # changes a decoder has to read before it knows wires
FOUND = "options words complaints beside found group enough holds".split()


def fetch(line, folder):
    """one file at one commit, whose blob id has to be right"""
    path = pathlib.Path(folder, place(line))
    if not path.exists():
        at = f"https://raw.githubusercontent.com/{line['repository']}/{line['commit']}/{urllib.parse.quote(line['path'])}"
        for wait in (1, 5, 20, 0):
            try:
                data = urllib.request.urlopen(at, timeout=120).read()
                break
            except OSError:
                if not wait:
                    raise
                time.sleep(wait)
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != line["blob"]:
            raise ValueError("another file came")
        path.parent.mkdir(exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}")      # another process may want this file too
        part.write_bytes(data)
        part.replace(path)
    return path


def place(line):
    """a folder for each repository"""
    return f"{line['repository'].replace('/', '+')}/{line['blob']}.sr"


def pairs(text):
    """a dict written as scl=0 sda=1"""
    return {k: int(v) if v.isdigit() else v for k, v in (p.split("=") for p in text.split())}


def words(some):
    return " ".join(f"{k}={v}" for k, v in some.items())


def moves(record):
    """changes and shortest pulse in samples of every wire"""
    many, short, last, before, at = {}, {}, {}, None, 0
    for raw in record.raw():
        if len(raw):
            whole = raw if before is None else numpy.concatenate([before, raw])
            for wire in record.names:
                level = whole[:, wire // 8] >> wire % 8 & 1
                edges = numpy.flatnonzero(level[1:] != level[:-1]) + at
                many[wire] = many.get(wire, 0) + len(edges)
                if wire in last:
                    edges = numpy.concatenate([[last[wire]], edges])
                if len(edges) > 1:
                    short[wire] = min(short.get(wire, 1 << 60), int(numpy.diff(edges).min()))
                if len(edges):
                    last[wire] = edges[-1]
            at += len(whole) - 1
            before = raw[-1:]
    return many, short


def look(job):
    line, folder = job
    try:
        record = records.Record(fetch(line, folder))
        many, short = moves(record)
        wires = [f"{at}={name}:{many.get(at, 0)}:{short.get(at, 0)}" for at, name in sorted(record.names.items())]
        same = hashlib.sha1()
        for raw in record.raw():
            same.update(raw.tobytes())
        return {**line, "rate": f"{record.rate or 0:g}", "samples": record.samples, "data": same.hexdigest()[:16],
                "wires": " ".join(w.replace(" ", "_") for w in wires)}
    except Exception as e:
        return {**line, "wires": f"FAILED {type(e).__name__} {e}"[:120]}


def find(job):
    """wires and rate of one recording, by names of its wires or by whatever a decoder reads best"""
    line, folder = job
    try:
        record = records.Record(fetch(line, folder))
        if not record.rate or record.rate < 1000:
            return {**line, "found": "no rate"}
        if line["kind"] not in choose.KINDS.values():
            return {**line, "found": "another protocol"}
        named = pairs(line["wires"])
        at = [w for w in named.values()]
        levels = record.window(at, replay.BEFORE, 2.0)
        if not len(levels) or (levels == levels[0]).all():
            return {**line, "found": "quiet"}
        roles = {r: i for i, r in enumerate(named)}
        free = any(r.startswith("any") for r in named)
        moving = [i for i in range(len(at)) if len(solve.edges(levels, i))]
        less, rate = solve.thin(levels, record.rate, moving)
        less = less[:(numpy.flatnonzero(less[1:] != less[:-1])[:MOST] + 2)[-1]]
        got = solve.solve(line["kind"], less, rate, {"any": moving} if free else roles)
        if not got:
            return {**line, "found": "no decoder reads this"}
        wires, options, many, bad, beside = got
        line = {**line, "wires": words({r: at[i] for r, i in wires.items()}), "options": words(options), "words": many, "complaints": bad,
                "beside": beside, "found": "by decoder" if free else "by names"}
        said = case(line)
        levels, less = (sum((some >> i & 1) << n for n, i in enumerate(wires.values())) for some in (levels, less))
        sent, bad = judge.sent(said.kind, less, rate, {r: n for n, r in enumerate(wires)}, said.options)
        line["group"] = replay.group(said, record, levels, sent, bad)
        enough, holds, why = causes.holds(said, less, rate, False)
        return {**line, "enough": "yes" if enough else "no", "holds": holds + (f", {why}" if why else "")}
    except Exception as e:
        return {**line, "found": f"failed {type(e).__name__} {e}"[:120]}


def case(line):
    """a line of our list as signals/replay.py knows recordings"""
    decoder = next((d for d, k in choose.KINDS.items() if k == line["kind"]), line["kind"])
    options = {k: v if k in ("cpol", "cpha") else str(v) for k, v in pairs(line["options"]).items()}
    return choose.Case(place(line), line["kind"], decoder, pairs(line["wires"]), options, line["found"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["look", "solve"])
    p.add_argument("list")
    p.add_argument("--files", default="files")
    p.add_argument("--part", default="1/1")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    pathlib.Path(args.files).mkdir(exist_ok=True)
    part, parts = map(int, args.part.split("/"))
    lines = list(csv.DictReader(open(args.list)))[part - 1::parts]
    more = {"look": ["rate", "samples", "data", "wires"], "solve": FOUND}[args.what]
    fields = list(dict.fromkeys([*lines[0], *more]))
    todo = [(line, args.files) for line in lines]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out, "w") as f:
        file = csv.DictWriter(f, fields, restval="", lineterminator="\n", extrasaction="ignore")
        file.writeheader()
        for out in pool.map({"look": look, "solve": find}[args.what], todo):
            file.writerow(out)
            f.flush()


if __name__ == "__main__":
    main()
