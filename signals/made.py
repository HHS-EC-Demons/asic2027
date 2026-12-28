# SPDX-License-Identifier: Apache-2.0
"""plays made traffic of nine protocols into our Verilog and checks each name, from rest or mid traffic, on still or noisy free wires

python3 signals/made.py --part 1/8 --out made1.csv
python3 signals/made.py --table made*.csv --copy docs/signals/made_copy.csv
python3 signals/made.py --count 1 --ms 40 --reader nine --program programs/nine.s
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import random
import statistics

import numpy

import readers
import replay
import traffic

BAUD, KBIT = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600], [1000, 500, 250, 125, 100, 83.333]
GAPS = [(0, 0), (0, 2), (0, 30)]        # bits between bytes of a uart
ROLES = {"uart": {"tx": "data"}, "spi": {"cs": "cs", "sck": "clk"}, "i2c": {"scl": "scl", "sda": "sda"},
         "usb": {"dm": "dm", "dp": "dp"}, "eth": {"rd": "data"}, "jtag": {k: k for k in ("tdo", "tms", "tck", "tdi")},
         "swd": {"clk": "swclk", "dio": "swdio"}, "ps2": {"clk": "clk", "data": "data"}, "can": {"rx": "data"}}


def some(r, least, most):
    return [r.randrange(256) for _ in range(r.randrange(least, most))]


def settings(kind, r):
    """what stays alike in one wave"""
    how = {"rest": r.choice([3e4, 2e5, 1e6])}
    if kind == "uart":
        how |= {"baud": r.choice(BAUD), "flip": r.randrange(2), "gap": r.choice(GAPS)}
    elif kind == "spi":
        how |= {"half": r.choice([100, 250, 500, 1000, 5000]), "mode": r.randrange(4), "together": r.randrange(2)}
        how["together"] &= 1 - how["mode"] % 2      # a last edge which moves no data
    elif kind == "i2c":
        how |= {"khz": r.choice([50, 100, 400]), "to": r.sample([0xA0, 0x78, 0xD0, 0x91, 0x40, 0x3C], 2)}
    elif kind == "can":
        how |= {"kbit": r.choice(KBIT), "ids": [r.randrange(0x7F0) for _ in range(6)]}
    elif kind in ("jtag", "swd"):
        how |= {"half": r.choice([50, 125, 500, 2000]), "switch": r.randrange(2), "clock": r.randrange(2),
                "after": r.choice([0, 20])}
    elif kind == "eth":
        how |= {"jitter": r.choice([0, 1, 3, 5])}
    elif kind == "ps2":
        how |= {"period": r.uniform(60, 98)}
    elif kind == "usb":
        how["rest"] = 0
    return how


def piece(kind, r, how):
    if kind == "uart":
        return traffic.uart(r, how["baud"], how["flip"], some(r, 1, 40), how["gap"])[0]
    if kind == "spi":
        frames = [[(r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 130 if how["long"] else 9))]
                  for _ in range(r.randrange(1, 7))]
        return traffic.spi(r, how["half"], how["mode"], frames, how["together"])[0]
    if kind == "i2c":
        said = [[(r.choice(how["to"]), 0)] + [(b, 0) for b in some(r, *((6, 65) if how["long"] else (1, 6)))] for _ in range(r.randrange(1, 4))]
        return traffic.i2c(r, how["khz"], said)[0]
    if kind == "can":
        wide = how["ids"][0] & 1        # half of all buses use ids of 29 bits
        said = [(i * 0x42A5F & 0x1FFFFFFF if wide else i, wide, some(r, 0, 9))
                for i in (r.choice(how["ids"]) for _ in range(r.randrange(1, 4)))]
        return traffic.can(r, how["kbit"], said)[0]
    if kind == "jtag":
        return traffic.jtag(r, half=how["half"], switch=how["switch"], scans=r.randrange(2, 5), rest=how["clock"],
                            after=how["after"])[0]
    if kind == "swd":
        return traffic.swd(r, half=how["half"], switch=how["switch"], more=r.randrange(2, 20))[0]
    if kind == "ps2":
        keys = [r.choice([0x1C, 0x32, 0x21, 0xF0, 0x23, 0x5A]) for _ in range(r.randrange(1, 4))]
        return traffic.ps2(r, keys=keys, period_us=how["period"], gap_ms=(0.2, 2))[0]
    if kind == "usb":
        return traffic.usb(r, rest=0, count=9)[0]
    frames = [[0xFF] * 6 + [2, 0, 0, 0, 0, r.randrange(256)] + [8, 6] + [r.randrange(256) for _ in range(46)]
              for _ in range(r.randrange(1, 4))]
    return traffic.eth(r, frames, jitter=how["jitter"])[0]


def stream(kind, r, ms, long=0):
    """one long wave of many pieces with rests between, its wires, and what stays alike in it"""
    where = dict(zip(traffic.KINDS[kind], r.sample(range(4), 4)))
    how = settings(kind, r) | {"long": long}
    wave = traffic.Wires()
    wave.log, wave.t = [], r.uniform(1e5, 9e5)
    while wave.t < ms * 1e6:
        w = piece(kind, r, how)
        if not wave.log:
            wave.log.append((0.0, w.log[0][1]))
        wave.log += [(wave.t + t, c) for t, c in w.log]
        wave.t += w.t + how["rest"] * r.uniform(0.3, 1.7)
    return wave, where, how


def spare(r, end):
    """levels of a wire nobody uses, at one level or with changes now and then"""
    how = r.choice(["low", "high", "slow", "once", "noise"])
    v = how != "low" and r.randrange(2) or int(how == "high")
    if how in ("low", "high"):
        return how, [(0.0, int(how == "high"))]
    out, t = [(0.0, v)], 0.0
    while t < end:
        t += r.uniform(0.3, 1.7) * {"slow": 2e5, "once": end, "noise": 3e4}[how]
        v ^= 1
        out.append((t, v))
    return how, out


def levels(wave, where, r, start, noise):
    """clocks and levels of uio0 to uio7 with a program starting at some time in ns, and what spare wires do"""
    events = [(t, where[name], v) for t, change in wave.log for name, v in change.items() if name in where]
    beside = []
    for i in range(4) if noise else ():
        if i not in where.values():
            how, changes = spare(r, wave.t)
            beside.append(f"uio{i} {how}")
            events += [(t, i, v) for t, v in changes]
    level, out = 0xFF, []
    for t, i, v in sorted(events, key=lambda e: e[0]):
        level = level & ~(1 << i) | v << i
        k = max(0, int((t - start) * 0.06))
        if out and out[-1][0] == k:
            out[-1] = (k, level)
        else:
            out.append((k, level))
    if out[0][0] > 0:
        out.insert(0, (0, 0xFF))
    return out, int((wave.t - start) * 0.06), beside


def case(kind, seed, late, noise, ms=40, long=0):
    """a wave, its end, and every answer which is right about it"""
    r = random.Random(f"{kind}{seed}flow")
    wave, where, how = stream(kind, r, ms, long)
    start = r.uniform(0, 5e6) + 9e5 if late else 0
    at, end, beside = levels(wave, where, r, start, noise)
    wires = {role: where[name] for name, role in ROLES[kind].items()}
    name = {"eth": "ethernet"}.get(kind, kind)
    rate = how["baud"] if kind == "uart" else round(how["kbit"] * 1000) if kind == "can" else 0
    turned = bool(how["flip"]) if kind == "uart" else kind == "spi" and how["mode"] in (1, 2)
    data = [{"data": where[k]} for k in ("mosi", "miso")] if kind == "spi" else [{}]
    shown = {k: v for k, v in how.items() if k not in ("to", "ids")}
    return at, end, [readers.Answer(name, wires | d, rate, turned) for d in data], f"{shown} {' '.join(beside)}"


def one(job):
    args, kind, seed, late, noise = job
    if args.bauds:
        BAUD[:] = map(int, args.bauds.split(","))
    if args.gap:
        GAPS[:] = [(0, args.gap)]
    at, end, truth, how = case(kind, seed, late, noise, args.ms, args.long and seed % 2)
    reader = readers.READERS[args.reader]
    words, _, _ = replay.play(args, replay.frames(reader, args.program), numpy.array(at, "u8"), end)
    answer, _ = reader.read([w for _, w in words])
    verdict = "undecided" if not answer else "right" if any(replay.same(t, answer) for t in truth) else "wrong"
    free = "none" if len(traffic.KINDS[kind]) == 4 else "noise" if noise else "still"
    return {"kind": truth[0].kind, "seed": seed, "start": "mid traffic" if late else "rest", "free": free,
            "verdict": verdict, "ms": round(words[1][0] / replay.CLK * 1e3, 3) if answer else "",
            "truth": replay.told(truth), "answer": replay.told([answer]) if answer else "", "how": how}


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
                      *([f"{f(ms):.2f} ms" for f in (statistics.median, max)] if ms else ["", ""])])
    n = collections.Counter(r["verdict"] for r in rows)
    lines.append(["all", "", "", n["right"], n["undecided"], n["wrong"], "", ""])
    replay.grid(["traffic", "starts from", "free wires", "right", "no name", "wrong", "middle time", "longest time"], lines)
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
    todo = [(args, kind, seed + full[kind] * noise * args.count, late, noise) for late in (0, 1) for noise in (0, 1)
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
