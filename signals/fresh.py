# SPDX-License-Identifier: Apache-2.0
"""recordings of other people which nobody here has played before

python3 signals/fresh.py look list.csv --out names.csv      # names and rates in each file, plays nothing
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

import records  # noqa: E402


def fetch(line, folder):
    """one file at one commit, whose blob id has to be right"""
    path = pathlib.Path(folder, line["blob"] + ".sr")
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
        path.write_bytes(data)
    return path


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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["look"])
    p.add_argument("list")
    p.add_argument("--files", default="files")
    p.add_argument("--part", default="1/1")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    pathlib.Path(args.files).mkdir(exist_ok=True)
    part, parts = map(int, args.part.split("/"))
    lines = list(csv.DictReader(open(args.list)))[part - 1::parts]
    fields = [*lines[0], "rate", "samples", "data", "wires"]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out, "w") as f:
        file = csv.DictWriter(f, fields, restval="", lineterminator="\n")
        file.writeheader()
        for out in pool.map(look, [(line, args.files) for line in lines]):
            file.writerow(out)


if __name__ == "__main__":
    main()
