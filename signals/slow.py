# SPDX-License-Identifier: Apache-2.0
"""how soon nine.s names traffic which gives it little to go by, slow uarts, slow debug ports and a sensor beside two low wires

python3 signals/slow.py --kinds steady,text,parts --count 12 --out slow.csv
python3 signals/slow.py --kinds jtag,swd --count 40 --program programs/nine.s
python3 signals/slow.py --kinds dense --count 8
python3 signals/slow.py --kinds sensor --count 200
python3 signals/slow.py --table slow*.csv
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import pathlib
import pty
import random
import statistics
import subprocess
import tempfile

import numpy

import cases
import readers
import replay
import traffic

KINDS = {"steady": "random bytes without a rest", "text": "lines of text without a rest", "parts": "14 random bytes, then 0.3 s of rest",
         "jtag": "one jtag session, then silence", "swd": "one swd session, then silence", "dense": "swd without a pause",
         "sensor": "i2c reads of register 0 beside two low wires"}
RATES = {"jtag": [4000, 1000, 500, 250], "swd": [4000, 1000, 500, 250], "dense": [800, 600, 500, 400, 300, 250, 200],
         "sensor": [400, 100, 50]}      # kHz
SINGLE = [0x10, 0x20, 0x40]      # addresses with a single 1
BAUDS = [4800, 2400, 1200]
MOST = 21                   # s until a uart counts as one without a name
PART, REST = 14, .3         # bytes in a row, and s behind these


def letters(kind, r):
    line = r.choice(cases.LINES) if kind == "text" else ""
    while True:
        if line:
            yield from line.format(a=r.uniform(-50, 50), b=r.randrange(100), c=r.getrandbits(24)).encode()
        else:
            yield r.randrange(256)


def uart(kind, baud, seed):
    """clocks and levels, their end, an answer which is right, and when each byte ends

    odd seeds begin in traffic, and two seeds of four are turned around
    """
    turned = seed // 2 % 2
    r = random.Random(f"{kind}{baud}{turned}{seed}")
    bit, t, level, wave, ends = replay.CLK / baud, 30000.0, 1, [], []
    for n, b in enumerate(letters(kind, r), 1):
        for v in [0, *traffic.low(b, 8), 1]:
            if v != level:
                wave.append((t, v))
                level = v
            t += bit
        ends.append(t)
        if kind == "parts" and n % PART == 0:
            t += REST * replay.CLK
        if t >= MOST * replay.CLK:
            break
    start = 30000 + r.uniform(.1, 1) * replay.CLK if seed % 2 else 0
    first = next((v for t, v in reversed(wave) if t <= start), 1)
    at = [(0, 0xFE | first ^ turned)] + [(round(t - start), 0xFE | v ^ turned) for t, v in wave if t > start]
    return at, round(MOST * replay.CLK), readers.Answer("uart", {"data": 0}, baud, bool(turned)), [t - start for t in ends if t > start]


class Steady(random.Random):
    """random numbers of a session whose requests follow each other at once"""
    def uniform(self, a, b):
        return 0.0


def port(kind, khz, seed, ms=40):
    """a session of a debug port soon after our chip begins, and words of an id which this session reads first"""
    r = random.Random(f"short{kind}{seed}")
    plain = "jtag" if kind == "jtag" else "swd"
    where = dict(zip(traffic.KINDS[plain], r.sample(range(4), 4)))
    how = cases.settings(plain, r) | {"half": 500000 // khz}
    if kind == "dense":
        w, said = traffic.swd(Steady(seed), how["half"], more=60)
        begins = 197e3 + seed % 8 * 12.8e3
    else:
        w, said = cases.piece(kind, r, how)
        begins = (40 + seed % 7 * 40) * 1e3
    wave = traffic.Wires()
    wave.log, wave.t = [(0.0, w.log[0][1])] + [(begins + t, change) for t, change in w.log], ms * 1e6
    at, end, _ = cases.levels(wave, where, r, 0, 0)
    ident = said[0] if kind == "jtag" else said[0][3]
    return at, end, cases.truth(plain, where, how)[0], [ident & 0xFFFF, ident >> 16]


def sensor(kind, khz, seed, ms=40):
    """a master sets register 0 of a sensor once and reads two bytes again and again, while both free wires stay low"""
    r = random.Random(f"{kind}{khz}{seed}")
    to = r.choice(SINGLE) << 1
    reads = [[(to | 1, 0), (r.randrange(256), 0), (r.randrange(256), 1)] for _ in range(int(ms * khz / 27) + 1)]
    w, _ = traffic.i2c(r, khz, [[(to, 0), (0, 0)], *reads])
    where = dict(zip(traffic.KINDS["i2c"], r.sample(range(4), 2)))
    wave = traffic.Wires()
    wave.log, wave.t = [(0.0, w.log[0][1])] + [(1e5 + t, change) for t, change in w.log], ms * 1e6
    at, end, _ = cases.levels(wave, where, r, 0, 0)
    low = 15 & ~sum(1 << i for i in where.values())
    return [(k, v & ~low) for k, v in at if k < end], end, cases.truth("i2c", where, {})[0], []


def begun(args, sent, at, end, count):
    """first words with a clock each, where our simulator stops"""
    with tempfile.TemporaryDirectory() as tmp:
        pathlib.Path(tmp, "frames").write_text(sent)
        pathlib.Path(tmp, "changes").write_bytes(numpy.array(at, "<u4").tobytes())
        ours, theirs = pty.openpty()        # a terminal gets each line at once
        run = subprocess.Popen([args.play, f"{tmp}/frames", f"{tmp}/changes", str(end), "1"], stdout=theirs)
        os.close(theirs)
        words = []
        with open(ours) as lines:
            for line in lines:
                if not line[0].isdigit():
                    break
                clock, word = line.split()
                words.append((int(clock), int(word, 16)))
                if len(words) == count:
                    break
            run.kill()
            run.wait()
    return words


def one(job):
    args, kind, rate, seed = job
    debug = kind in ("jtag", "swd", "dense")
    at, end, truth, more = (port if debug else sensor if kind == "sensor" else uart)(kind, rate, seed)
    reader = readers.READERS["nine"]
    words = begun(args, replay.frames(reader, args.program), at, end, 2 + debug * (2 if kind == "jtag" else 3))
    answer, _ = reader.read([w for _, w in words])
    took = words[1][0] if answer else end
    verdict = "undecided" if not answer else "right" if readers.same(truth, answer) else "wrong"
    return {"kind": kind, "rate": rate, "seed": seed, "start": "mid traffic" if seed % 2 and kind not in RATES else "rest",
            "verdict": verdict, "ms": round(took / replay.CLK * 1e3, 3),
            "bytes": "" if kind in RATES else sum(t < took for t in more),
            "id": ["no", "yes"][verdict == "right" and [w for _, w in words[-2:]] == more] if debug else "",
            "truth": readers.told([truth]), "answer": readers.told([answer]) if answer else ""}


def table(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["kind"], int(r["rate"])].append(r)
    lines = []
    for (kind, rate), rs in by.items():
        n = collections.Counter(r["verdict"] for r in rs)
        right = [r for r in rs if r["verdict"] == "right"]
        ms, sent = [float(r["ms"]) for r in right], [int(r["bytes"]) for r in right if r["bytes"] != ""]
        lines.append([KINDS[kind], f"{rate:,} {'kHz' if kind in RATES else 'baud'}", n["right"], n["undecided"], n["wrong"],
                      *([f"{f(ms):,.3g} ms" for f in (statistics.median, max)] if ms else ["", ""]),
                      *([f"{f(sent):.0f}" for f in (statistics.median, max)] if sent else ["", ""]),
                      sum(r["id"] == "yes" for r in rs) if rs[0]["id"] else ""])
    replay.grid(["traffic", "rate", "right", "no name", "wrong", "middle time", "longest time", "middle bytes", "most bytes", "first id told"], lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kinds", default=",".join(KINDS), help="a few kinds with commas")
    p.add_argument("--first", type=int, default=0, help="first seed")
    p.add_argument("--count", type=int, default=12, help="tries for each rate")
    p.add_argument("--program", help="another program file which answers in words of nine.s")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--out", default="slow.csv")
    p.add_argument("--table", nargs="+", help="files of earlier runs, to print one table")
    args = p.parse_args()
    if args.table:
        return table([r for f in args.table for r in csv.DictReader(open(f))])
    todo = [(args, kind, rate, seed) for kind in args.kinds.split(",") for rate in RATES.get(kind, BAUDS)
            for seed in range(args.first, args.first + args.count)]
    rows = []
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        for r in pool.map(one, todo):
            rows.append(r)
            print(*r.values(), sep=", ", flush=True)
    with open(args.out, "w", newline="") as f:
        file = csv.DictWriter(f, rows[0], lineterminator="\n")
        file.writeheader()
        file.writerows(rows)
    table(rows)


if __name__ == "__main__":
    main()
