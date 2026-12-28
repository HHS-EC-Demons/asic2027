# SPDX-License-Identifier: Apache-2.0
"""plays recordings of real devices into pads of our Verilog and compares each answer with sigrok

python3 signals/replay.py dumps sigrok-test --reader identify --part 1/8 --out part.csv
python3 signals/replay.py --table part*.csv
python3 signals/replay.py --frames           # what a host sends before play starts

protocol, wire order and rate stay hidden, a chip only gets levels on uio0 to uio3
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import pathlib
import random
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
BEFORE, AFTER = 2e-3, 2.0           # seconds played before and after a first change
FIELDS = ("path decoder source group row truth pads answer verdict ms sent got missing wrong extra lost "
          "seconds clocks").split()


def frames(reader, file):
    """host frames which load and start a program, one a line with command byte first"""
    prog = asm.assemble(pathlib.Path(file or HERE.parent / reader.program).read_text())
    code = [half for w in prog.code for half in (w & 0xFFFF, w >> 16)]
    out = [[1 << 4, 0, *code]] + [[2 << 4, at, word] for at, word in prog.data.items()]
    return "".join(" ".join(f"{w:x}" for w in f) + "\n" for f in out + reader.frames + [[6 << 4, 0]])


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
        return [readers.Answer("spi", {"cs": pads["cs"], "clk": pads["clk"], "data": pads[role]}, turned=turned)
                for role in ("mosi", "miso") if role in pads]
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


def play(args, reader, changes, end):
    with tempfile.TemporaryDirectory() as tmp:
        pathlib.Path(tmp, "frames").write_text(frames(reader, args.program))
        changes.astype("<u4").tofile(f"{tmp}/changes")
        out = subprocess.run([args.play, f"{tmp}/frames", f"{tmp}/changes", str(end), "1"],
                             capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"play ended with {out.returncode}, {out.stderr[-200:]}")
    pulled = [line.split() for line in out.stdout.splitlines()]
    status = next(p[1:] for p in pulled if p[0] == "status")
    return [(int(p[0]), int(p[1], 16)) for p in pulled if p[0].isdigit()], int(status[6], 16), int(pulled[-1][1])


def one(args, case):
    record = records.Record(pathlib.Path(args.files[0], case.path))
    reader = readers.READERS[args.reader]
    r = random.Random(f"{args.seed} {case.path} {case.decoder}")
    pads = dict(zip(case.wires, r.sample(range(4), len(case.wires))))
    out = {"path": case.path, "decoder": case.decoder, "source": case.source, "row": row(case, reader),
           "truth": told(truths(case, pads)), "pads": " ".join(f"{k}{v}" for k, v in pads.items())}
    if not record.rate or record.rate < 1000 or not record.samples:
        return {**out, "group": "no rate"}
    if choose.MADE.search(case.path):
        return {**out, "group": "made"}
    levels = record.window(list(case.wires.values()), BEFORE, AFTER)
    if not len(levels) or (levels == levels[0]).all():
        return {**out, "group": "quiet"}
    at = {role: i for i, role in enumerate(case.wires)}
    sent, bad = judge.sent(case.kind, levels, record.rate, at, case.options) if case.decoder in choose.KINDS else ({}, 0)
    out["group"] = group(case, record, levels, sent, bad)
    out["seconds"] = round(len(levels) / record.rate, 3)

    moved = numpy.concatenate([[0], numpy.flatnonzero(levels[1:] != levels[:-1]) + 1])
    clocks = (moved * (CLK / record.rate) + r.random()).astype("u8")
    seen = numpy.full(len(moved), 0xFF & ~sum(1 << p for p in pads.values()), "u8")     # a free pad has a pull up
    for i, pad in enumerate(pads.values()):
        seen |= (levels[moved].astype("u8") >> i & 1) << pad
    words, tape, clocks_run = play(args, reader, numpy.column_stack([clocks, seen]), int(len(levels) * CLK / record.rate))

    answer, traffic = reader.read([w for _, w in words])
    right = [t for t in truths(case, pads) if answer and same(t, answer)]
    out["verdict"] = "undecided" if not answer else "right" if right else "wrong"
    out["lost"], out["clocks"] = tape >> 11 & 1, clocks_run
    if answer:
        out["answer"] = told([answer])
        out["ms"] = round((words[1][0] - (clocks[1] if len(clocks) > 1 else 0)) / CLK * 1e3, 3)
    if case.kind in reader.kinds and sent:
        role = next((k for k, v in pads.items() if answer and right and v == answer.wires.get("data")), None)
        want = sent.get(role) or sent.get("sda") or max(sent.values(), key=len)
        out["sent"] = len(want)
        if right:
            kept = judge.compare(want, traffic)
            out.update(got=len(traffic), **kept._asdict())
    return out


def safe(job):
    try:
        return one(*job)
    except Exception:
        return {"path": job[1].path, "decoder": job[1].decoder, "group": "failed",
                "answer": traceback.format_exc()[-300:].replace("\n", " ")}


def table(rows):
    """one line for each kind of traffic, then recordings left out of it"""
    by = collections.defaultdict(list)
    for r in rows:
        if not r["group"]:
            by[r["row"]].append(r)
    order = ["uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
    print("| traffic | devices | recordings | right | wrong | undecided | words sent | missing | wrong words | extra |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for name in sorted(by, key=lambda n: (n not in order, order.index(n) if n in order else 0, n)):
        rs = by[name]
        n = collections.Counter(r["verdict"] for r in rs)
        named = [r for r in rs if r["verdict"] == "right"]
        words = [sum(int(r[k] or 0) for r in named) for k in ("sent", "missing", "wrong", "extra")]
        print(f"| {name} | {len({choose.folder(r['path']) for r in rs})} | {len(rs)} | {n['right']} | {n['wrong']} "
              f"| {n['undecided']} | " + " | ".join(map(str, words)) + " |")
    print("left out", dict(collections.Counter(r["group"] for r in rows if r["group"])))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="*")
    p.add_argument("--table", action="store_true")
    p.add_argument("--frames", action="store_true")
    p.add_argument("--reader", default="identify", choices=readers.READERS)
    p.add_argument("--program", help="another program file which answers in this reader's words")
    p.add_argument("--play", default=str(HERE / "obj" / "play"))
    p.add_argument("--part", default="1/1")
    p.add_argument("--seed", default="1")
    p.add_argument("--only", default="", help="part of a path")
    p.add_argument("--out")
    args = p.parse_args()
    if args.frames:
        return print(frames(readers.READERS[args.reader], args.program), end="")
    if args.table:
        return table([r for f in args.files for r in csv.DictReader(open(f))])
    chosen = choose.cases(*args.files)
    part, parts = map(int, args.part.split("/"))
    todo = [c for c in chosen if args.only in c.path][part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out or os.devnull, "w") as f:
        file, log = csv.DictWriter(f, FIELDS, restval=""), csv.DictWriter(sys.stdout, FIELDS, restval="")
        file.writeheader()
        for out in pool.map(safe, [(args, c) for c in todo]):
            file.writerow(out)
            log.writerow(out)
            sys.stdout.flush()


if __name__ == "__main__":
    main()
