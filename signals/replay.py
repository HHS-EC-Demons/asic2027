# SPDX-License-Identifier: Apache-2.0
"""plays recordings of real devices into pads of our Verilog and compares each answer with sigrok

python3 signals/replay.py dumps sigrok-test --reader identify --part 1/8 --out part.csv
python3 signals/replay.py --table part*.csv
python3 signals/replay.py dumps sigrok-test --damage glitches --after 0.5 --out part.csv
python3 signals/replay.py --frames           # what a host sends before play starts

protocol, wire order and rate stay hidden, a chip only gets levels on uio0 to uio3
"""

import argparse
import collections
import concurrent.futures
import csv
import hashlib
import os
import pathlib
import random
import statistics
import subprocess
import sys
import tempfile
import traceback

import numpy

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools")]

import asm  # noqa: E402
import choose  # noqa: E402
import judge  # noqa: E402
import readers  # noqa: E402
import records  # noqa: E402

CLK = 60e6
CHIP = b"".join(p.read_bytes() for p in sorted([*HERE.parent.glob("src/*.v"), *HERE.parent.glob("test/sram_model/*.v"),
                                                HERE / "play.cpp"]))
BEFORE = 2e-3                       # seconds played before a first change
DAMAGE = {
    "none": "as recorded",
    "glitches": "a pulse of 1 to 3 clocks added for every 200 edges",
    "lost": "a pulse left out for every 200 edges",
    "drift": "time runs up to 2% slower, then up to 2% faster",
    "jitter": "each edge up to 3 clocks early or late",
}
CAUSES = ["a false name fits too", "over 511 changes had to wait", "shorter than 20 ms", "too few good words"]
FIELDS = ("path decoder source group row damage truth pads answer verdict ms sent got missing wrong extra early "
          "their_missing their_wrong their_extra lost seconds clocks said").split()


def frames(reader, file):
    """host frames for a program of a reader"""
    return loaded(asm.assemble(pathlib.Path(file or HERE.parent / reader.program).read_text()), reader.frames)


def loaded(prog, more=()):
    """host frames which load and start a program, one a line with command byte first"""
    code = [half for w in prog.code for half in (w & 0xFFFF, w >> 16)]
    out = [[1 << 4, 0, *code]] + [[2 << 4, at, word] for at, word in prog.data.items()]
    return "".join(" ".join(f"{w:x}" for w in f) + "\n" for f in [*out, *more, [6 << 4, 0]])


def group(case, record, levels, sent, bad):
    """why a recording is not in our main table, or none"""
    if case.decoder not in choose.KINDS:
        return ""
    if case.bits() and record.rate < 4 * case.bits():
        return "slow"
    if case.kind in choose.CLOCKS:
        at = list(case.wires).index(choose.CLOCKS[case.kind])
        clock = levels >> at & 1
        pulses = numpy.sort(numpy.diff(numpy.flatnonzero(clock[1:] != clock[:-1])))
        if len(pulses) and pulses[len(pulses) // 10] < 2:
            return "slow"
    whole = max(map(len, sent.values()))
    return "" if whole and bad * 10 <= whole else "unread"


def truths(case, pads):
    """every answer which is right about a recording, none if it has none of nine names"""
    if case.kind == "uart":
        return [readers.Answer("uart", {"data": pads[role]}, case.bits(), case.options.get(f"invert_{role}") == "yes")
                for role in case.wires]
    if case.kind == "spi" and "cs" in case.wires and case.options.get("cs_polarity") != "active-high":
        turned = case.options.get("cpol", "0") != case.options.get("cpha", "0")
        ways = [turned, not turned] if case.options.get("edges") == "both" else [turned]        # same words on both edges
        return [readers.Answer("spi", {"cs": pads["cs"], "clk": pads["clk"], "data": pads[role]}, turned=way)
                for role in ("mosi", "miso") if role in pads for way in ways]
    if case.kind == "can":
        return [readers.Answer("can", {"data": pads["can_rx"]}, case.bits())]
    if case.kind in ("i2c", "jtag", "swd", "ps2") or case.kind == "usb" and case.bits() < 2e6:
        return [readers.Answer(case.kind, dict(pads))]
    return []


def row(case, reader):
    """line of our table a recording belongs to"""
    o = case.options
    if case.decoder not in choose.KINDS:
        return "other protocols"
    if case.kind == "uart":
        eight = int(o.get("data_bits", 8)) + (o.get("parity", "none") not in ("none", "ignore")) == 8
        known = any(abs(r - case.bits()) < .03 * r for r in reader.rates["uart"])
        return "uart" if eight and known else "uart at another rate or word length"
    if case.kind == "spi" and not truths(case, case.wires):
        return "spi without a low select"
    if case.kind == "usb" and case.bits() > 2e6:
        return "usb full speed"
    return case.kind


def same(want, got):
    return (want.kind, want.wires, want.turned) == (got.kind, got.wires, got.turned) \
        and abs(want.rate - got.rate) <= .03 * want.rate


def told(words):
    """a list of answers in few letters"""
    return "/".join(a.kind + "".join(f" {k}{v}" for k, v in a.wires.items()) + (f" {a.rate}" if a.rate else "")
                    + (" turned" if a.turned else "") for a in words)


def played(args, sent, changes, end):
    """what play prints, from a file if same chip, program and levels were played before"""
    levels = changes.astype("<u4").tobytes()
    name = hashlib.sha256(CHIP)
    name.update(sent.encode() + levels + str(end).encode())
    kept = pathlib.Path(args.kept, name.hexdigest())
    if not kept.exists():
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "frames").write_text(sent)
            pathlib.Path(tmp, "changes").write_bytes(levels)
            out = subprocess.run([args.play, f"{tmp}/frames", f"{tmp}/changes", str(end), "1"],
                                 capture_output=True, text=True)
        if out.returncode:
            raise RuntimeError(f"play ended with {out.returncode}, {out.stderr[-200:]}")
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(out.stdout)
    return kept.read_text()


def play(args, sent, changes, end):
    """words with a clock each, state of our tape, and clocks in all"""
    pulled = [line.split() for line in played(args, sent, changes, end).splitlines()]
    status = next(p[1:] for p in pulled if p[0] == "status")
    return [(int(p[0]), int(p[1], 16)) for p in pulled if p[0].isdigit()], int(status[6], 16), int(pulled[-1][1])


def apart(clocks, seen, pads):
    """times at which each pad changes"""
    return {p: clocks[1:][(seen[1:] ^ seen[:-1]) >> p & 1 == 1].astype("i8") for p in pads}


def together(first, times):
    """changes of all pads, and two changes of one pad on one clock are none"""
    odd = {p: numpy.unique(t, return_counts=True) for p, t in times.items()}
    odd = {p: t[n % 2 == 1] for p, (t, n) in odd.items()}
    at = numpy.unique(numpy.concatenate(list(odd.values())))
    seen = numpy.full(len(at) + 1, first, "u8")
    for p, t in odd.items():
        seen[1:] ^= (numpy.searchsorted(t, at, "right") & 1).astype("u8") << p
    return numpy.concatenate([[0], at]).astype("u8"), seen


def harmed(damage, clocks, seen, pads, r):
    """what a worse line would make of a recording"""
    times = apart(clocks, seen, pads)
    edges = [(p, i) for p, t in times.items() for i in range(len(t) - 1)]
    some = r.sample(edges, max(1, len(edges) // 200)) if edges else []
    if damage == "glitches":
        for p, i in some:
            at = r.randrange(times[p][i], times[p][i + 1])
            times[p] = numpy.append(times[p], [at, at + r.randint(1, 3)])
    elif damage == "lost":
        for p in times:
            gone = {i + k for q, i in some if q == p for k in (0, 1)}
            if len(gone) % 2:           # two pulses in a row share an edge
                gone.discard(max(gone))
            times[p] = numpy.delete(times[p], sorted(gone))
    elif damage == "drift":
        whole = float(clocks[-1]) or 1.0
        for p, t in times.items():
            times[p] = (t + 0.02 * whole / (2 * numpy.pi) * (numpy.cos(2 * numpy.pi * t / whole) - 1)).astype("i8")
    elif damage == "jitter":
        shake = numpy.random.default_rng(r.getrandbits(32))
        for p, t in times.items():
            moved = numpy.maximum(t + shake.integers(-3, 4, len(t)), 1)
            times[p] = numpy.maximum.accumulate(moved - numpy.arange(len(t))) + numpy.arange(len(t))
    return together(seen[0], times)


def one(args, case):
    if len(case.wires) > 4:
        return {"path": case.path, "decoder": case.decoder, "group": "more than four wires"}
    record = records.Record(pathlib.Path(args.files[0], case.path))
    reader = readers.READERS[args.reader]
    r = random.Random(f"{args.seed} {case.path} {case.decoder}")
    pads = dict(zip(case.wires, r.sample(range(4), len(case.wires))))
    out = {"path": case.path, "decoder": case.decoder, "source": case.source, "row": row(case, reader),
           "damage": args.damage, "truth": told(truths(case, pads)), "pads": " ".join(f"{k}{v}" for k, v in pads.items())}
    if not record.rate or record.rate < 1000 or not record.samples:
        return {**out, "group": "no rate"}
    if choose.MADE.search(case.path):
        return {**out, "group": "made"}
    levels = record.window(list(case.wires.values()), BEFORE, args.after)
    if not len(levels) or (levels == levels[0]).all():
        return {**out, "group": "quiet"}
    at = {role: i for i, role in enumerate(case.wires)}
    sent, bad = judge.sent(case.kind, levels, record.rate, at, case.options) if case.decoder in choose.KINDS else ({}, 0)
    sent = judge.first_bits(sent)
    out["group"] = group(case, record, levels, sent, bad)
    out["seconds"] = round(len(levels) / record.rate, 3)
    if args.look:
        return {**out, "sent": " ".join(f"{k}{len(v)}" for k, v in sent.items()), "wrong": bad}

    moved = numpy.concatenate([[0], numpy.flatnonzero(levels[1:] != levels[:-1]) + 1])
    clocks = (moved * (CLK / record.rate) + r.random()).astype("u8")
    seen = numpy.full(len(moved), 0xFF & ~sum(1 << p for p in pads.values()), "u8")     # a free pad has a pull up
    for i, pad in enumerate(pads.values()):
        seen |= (levels[moved].astype("u8") >> i & 1) << pad
    end = int(len(levels) * CLK / record.rate)
    rest = int(args.rest * CLK)
    if args.damage != "none":
        if out["group"] or not sent:
            return {**out, "group": out["group"] or "other protocols"}
        clocks, seen = harmed(args.damage, clocks, seen, pads.values(), r)
        end = max(end, int(clocks[-1]) + 1)
        whole = numpy.repeat(seen.astype("u1"), numpy.diff(numpy.append(clocks, end)).astype("i8"))     # a byte for each clock
        theirs = judge.first_bits(judge.sent(case.kind, whole, CLK, pads, case.options)[0])
    words, tape, clocks_run = play(args, frames(reader, args.program), numpy.column_stack([clocks, seen]), end + rest)

    answer, traffic = reader.read([w for _, w in words])
    right = [t for t in truths(case, pads) if answer and same(t, answer)]
    out["verdict"] = "undecided" if not answer else "right" if right else "wrong"
    out["lost"], out["clocks"] = tape >> 11 & 1, clocks_run
    if out["verdict"] == "wrong":
        out["said"] = " ".join(f"{w:x}" for _, w in words[:10])     # why a false name came
    if answer:
        out["answer"] = told([answer])
        out["ms"] = round((words[1][0] - (clocks[1] if len(clocks) > 1 else 0)) / CLK * 1e3, 3)
    if case.kind in reader.kinds and sent:
        role = next((k for k, v in pads.items() if answer and right and v == answer.wires.get("data")), None)
        role = role if sent.get(role) else "any" if "any" in sent else max(sent, key=lambda k: len(sent[k]))
        want = sent[role]
        out["sent"] = len(want)
        if args.damage != "none":
            out.update({f"their_{k}": v for k, v in judge.compare(want, theirs[role])._asdict().items() if k != "early"})
        if right:
            kept = judge.compare(want, traffic)
            out.update(got=len(traffic), **kept._asdict())
    return out


def seconds(args, case):
    """how long a recording plays, so long ones can start first"""
    try:
        record = records.Record(pathlib.Path(args.files[0], case.path))
        return min(record.samples / record.rate, args.after)
    except Exception:
        return 0


def safe(job):
    try:
        return one(*job)
    except Exception:
        return {"path": job[1].path, "decoder": job[1].decoder, "group": "failed",
                "answer": traceback.format_exc()[-300:].replace("\n", " ")}


def grid(heads, lines):
    print("| " + " | ".join(heads) + " |", "|---" * len(heads) + "|", sep="\n")
    for cells in lines:
        print("| " + " | ".join(map(str, cells)) + " |")
    print()


def cause(r):
    """why a recording has no right name"""
    if r["verdict"] == "wrong":
        return "a false name fits too"
    if r["lost"] == "1":
        return "over 511 changes had to wait"
    return "shorter than 20 ms" if float(r["seconds"]) < .02 else "too few good words"


def table(rows):
    """one line for each kind of traffic and damage, first kinds with a name, then all others, then why some have no right name"""
    by = collections.defaultdict(list)
    for r in rows:
        if not r["group"]:
            by[r["damage"], r["row"]].append(r)
    harm = any(damage != "none" for damage, _ in by)
    order = ["uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
    keys = sorted(by, key=lambda k: (list(DAMAGE).index(k[0]), order.index(k[1]) if k[1] in order else 9, k[1]))
    named, others, why = [], [], []
    for damage, name in keys:
        rs = by[damage, name]
        n = collections.Counter(r["verdict"] for r in rs)
        first = [damage] * harm + [name, len({choose.folder(r["path"]) for r in rs}), len(rs)]
        if name not in order:
            others.append(first + [n["undecided"], n["wrong"], n["right"]])
            continue
        good = [r for r in rs if r["verdict"] == "right"]
        clean = [r for r in good if int(r["sent"] or 0) and not any(int(r[k]) for k in ("missing", "wrong", "extra"))]
        words = ["sent", "early", "missing", "wrong", "extra"] + ["their_missing", "their_wrong", "their_extra"] * harm
        rest = [r for r in rs if r["verdict"] != "right"]
        ms = [float(r["ms"]) for r in good]
        named.append(first + [n["right"], n["wrong"], n["undecided"], f"{statistics.median(ms):.3g} ms" if ms else "", len(clean)]
                     + [sum(int(r.get(k) or 0) for r in good) for k in words] + [sum(int(r["sent"] or 0) for r in rest)])
        why.append([damage] * harm + [name] + [sum(cause(r) == c for r in rest) for c in CAUSES])
    first = ["damage"] * harm + ["traffic", "devices", "recordings"]
    grid(first + ["right", "wrong", "no name", "middle time to a right name", "every word right",
                  "words sent", "before our tape", "missing in all", "wrong words", "extra"]
         + ["missing by sigrok", "wrong by sigrok", "extra by sigrok"] * harm + ["words without a right name"], named)
    if others:
        grid(first + ["no name", "a wrong name", "a right name"], others)
    grid(["damage"] * harm + ["traffic", *CAUSES], why)
    print("left out", dict(collections.Counter(r["group"] for r in rows if r["group"])))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="*")
    p.add_argument("--table", action="store_true")
    p.add_argument("--frames", action="store_true")
    p.add_argument("--look", action="store_true", help="only read with sigrok, play nothing")
    p.add_argument("--reader", default="identify", choices=readers.READERS)
    p.add_argument("--program", help="another program file which answers in this reader's words")
    p.add_argument("--play", default=str(HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(HERE / "obj" / "kept"), help="folder with output of earlier plays")
    p.add_argument("--part", default="1/1")
    p.add_argument("--damage", default="none", choices=DAMAGE)
    p.add_argument("--after", type=float, default=2.0, help="seconds played after a first change")
    p.add_argument("--rest", type=float, default=0.0, help="seconds in which wires stay as a recording left these")
    p.add_argument("--seed", default="1")
    p.add_argument("--only", default="", help="part of a path")
    p.add_argument("--out")
    args = p.parse_args()
    if args.frames:
        return print(frames(readers.READERS[args.reader], args.program), end="")
    if args.table:
        return table([r for f in args.files for r in csv.DictReader(open(f))])
    chosen = [c for c in choose.cases(*args.files) if args.only in c.path]
    part, parts = map(int, args.part.split("/"))
    todo = sorted(chosen, key=lambda c: -seconds(args, c))[part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out or os.devnull, "w") as f:
        file, log = csv.DictWriter(f, FIELDS, restval=""), csv.DictWriter(sys.stdout, FIELDS, restval="")
        file.writeheader()
        for out in pool.map(safe, [(args, c) for c in todo]):
            file.writerow(out)
            log.writerow(out)
            sys.stdout.flush()


if __name__ == "__main__":
    main()
