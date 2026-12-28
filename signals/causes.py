# SPDX-License-Identifier: Apache-2.0
"""sorts recordings without a right name by cause, for programs/nine.s

python3 signals/causes.py docs/signals/nine.csv dumps sigrok-test --out causes.csv
python3 signals/causes.py --table causes.csv
"""

import argparse
import collections
import concurrent.futures
import csv
import os
import pathlib

import numpy

import choose
import facts
import judge
import readers
import records
import replay

HELP = {                            # what would give a name, for each cause
    "a protocol outside our list": "nothing, since no name is right",
    "a rate outside our list": "a longer list of rates",
    "a word of 7 or 9 bits": "a round for each word length",
    "a long id or a can fd frame": "a round for each format of can",
    "no select wire goes low": "a round without a select wire",
    "a rate of 12 Mbit/s": "a program for full speed only",
    "a false name came first": "stricter checks in a round",
    "fewer than 3 frames or messages": "a lower need, but then false names come first more often",
    "first 7 bits all equal": "a look at more bits of a frame",
    "data moves while its clock holds": "a reader which allows this",
    "a frame under 8 clocks between good ones": "a reader which skips such a frame",
    "no device answers": "a name without an answer, but then other clocked traffic passes",
    "no byte after an address": "a name from addresses alone",
    "sda moves inside a byte": "a reader which allows this",
    "good ones over 100 ms apart": "longer rounds",
    "clock over 10 MHz": "a faster reader",
    "too few words for a name": "a lower need, but then false names come first more often",
    "a mark is gone after 511 changes": "a longer tape on a chip",
    "enough words but no name": "a look at each one",
    "sampled too slowly for our rule": "nothing, a poor recording",
    "sigrok finds nothing or complains": "nothing, a poor recording",
    "no sample rate": "nothing, a poor recording",
    "made by software": "nothing, no real device",
    "no edge": "nothing, an empty recording",
    "more than four wires": "nothing, our tape hears four wires",
}
LEFT_OUT = {"slow": "sampled too slowly for our rule", "unread": "sigrok finds nothing or complains", "no rate": "no sample rate",
            "made": "made by software", "quiet": "no edge", "more than four wires": "more than four wires"}
NEEDS = {"uart": 8, "spi": 3, "i2c": 3, "usb": 1, "jtag": 1, "swd": 1, "ps2": 2, "can": 1}


def alone(byte):
    """true if a rate shows in a byte, as one bit differs from both beside it, but not every bit does"""
    turns = [(byte >> i ^ byte >> i + 1) & 1 for i in range(7)]
    return any(a and b for a, b in zip(turns, turns[1:])) and not all(turns)


def useful(case, levels, rate, at):
    """samples at which bytes, frames, messages, packets, ids or keys lie which our program can count"""
    if case.kind == "spi":
        said = judge.sigrok(levels, rate, judge.called("spi", at, {k: v for k, v in case.options.items() if k in ("cpol", "cpha")}),
                            "spi=mosi-transfer:miso-transfer")
        firsts = [(c, text.at) for c, text in said if text.split() and int(text.split()[0], 16) >> 1 not in (0, 127)]
        return max(([t for c, t in firsts if c == wire] for wire in {c for c, _ in firsts}), key=len, default=[])
    sent, _ = judge.sent(case.kind, levels, rate, at, case.options)
    if case.kind == "uart":
        return max(([w.at for w in words if alone(w)] for words in sent.values()), key=len)
    if case.kind == "i2c":
        words = sent["sda"] + [0x200]
        return [a.at for a, b in zip(words, words[1:]) if a >> 9 == 1 and not a & 1 and b >> 9 == 0]
    if case.kind == "ps2":
        return [w.at for w in sent["any"]]
    if case.kind in ("usb", "can"):
        return [0 for w in sent["any"] if isinstance(w, int) and w >> 15]
    return [0] * (len(sent["any"]) // 2)


def cause(row, case, root, after):
    """why a recording has no right name, and how much of what a name needs it holds"""
    if row["group"]:
        return LEFT_OUT.get(row["group"], row["group"]), ""
    if row["verdict"] == "wrong":
        return "a false name came first", first_levels(case, root, after)
    if row["row"] == "other protocols":
        return "a protocol outside our list", ""
    if row["row"] == "usb full speed":
        return "a rate of 12 Mbit/s", ""
    if row["row"] == "spi without a low select":
        return "no select wire goes low", ""
    if row["row"] == "uart at another rate or word length":
        known = any(abs(r - case.bits()) < .03 * r for r in readers.Nine.rates["uart"] + readers.Nine.rare)
        return "a word of 7 or 9 bits" if known else "a rate outside our list", ""
    record = records.Record(pathlib.Path(root, case.path))
    levels = record.window(list(case.wires.values()), replay.BEFORE, after)
    roles = {role: i for i, role in enumerate(case.wires)}
    if case.kind in ("spi", "i2c"):
        found = facts.i2c(levels, record.rate, roles) if case.kind == "i2c" else \
            facts.spi(levels, record.rate, roles, case.options.get("cpol", "0") != case.options.get("cpha", "0"))
        why = facts.why_i2c(found) if case.kind == "i2c" else facts.why_spi(found)
        return (why or ("a mark is gone after 511 changes" if row["lost"] == "1" else "enough words but no name"),
                ", ".join(f"{k} {v}" for k, v in found.items() if v or k in ("good", "falls", "frames", "messages")))
    at = useful(case, levels, record.rate, roles)
    if case.kind == "can" and (not at or "can_fd" in case.path):
        return "a long id or a can fd frame", ""
    need = NEEDS[case.kind] * (2 if case.kind == "uart" and case.bits() > 300000 else 1)
    if len(at) < need:
        return "too few words for a name", f"{len(at)} of {need}"
    least = min(b - a for a, b in zip(at, at[need - 1:])) / record.rate
    return ("a mark is gone after 511 changes" if row["lost"] == "1" else "enough words but no name",
            f"{len(at)} of {need} and {need} within {least * 1e3:.3g} ms")


def first_levels(case, root, after):
    record = records.Record(pathlib.Path(root, case.path))
    levels = record.window(list(case.wires.values()), replay.BEFORE, after)
    at = numpy.flatnonzero(levels[1:] != levels[:-1])
    return "; ".join([f"{len(at)} changes in {(at[-1] - at[0]) / record.rate * 1e3:.4g} ms"]
                     + [f"{role} {facts.runs(levels, i, record.rate)}" for i, role in enumerate(case.wires)])


def safe(job):
    try:
        why, enough = cause(*job)
        if why == "enough words but no name":
            enough += "; " + first_levels(*job[1:])
        return why, enough
    except Exception as e:
        return "enough words but no name", f"{type(e).__name__} {e}"[:80]


def table(rows):
    order = [*readers.Nine.kinds, "uart at another rate or word length", "spi without a low select", "usb full speed", "other protocols"]
    n = collections.Counter((r["cause"], r["row"]) for r in rows if r["cause"])
    lines = []
    for c, helps in HELP.items():
        by = {k: v for (cause, k), v in n.items() if cause == c}
        if by:
            left = c in LEFT_OUT.values()
            kinds = sorted(by, key=lambda k: (-by[k], k))
            lines.append([c, sum(by.values()), "" if left else ", ".join(f"{by[k]} {k}" for k in kinds), helps])
    replay.grid(["cause", "recordings", "traffic", "what would give a name"], lines)
    false = collections.Counter((r["row"], r["answer"].split()[0]) for r in rows if r["cause"] == "a false name came first")
    replay.grid(["traffic", "false name", "recordings"],
                [[*k, v] for k, v in sorted(false.items(), key=lambda i: (order.index(i[0][0]) if i[0][0] in order else 99, -i[1]))])
    for r in rows:
        if r["cause"] == "enough words but no name":
            print(r["path"], r["truth"], r["enough"], r["seconds"], sep=", ")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+")
    p.add_argument("--table", action="store_true")
    p.add_argument("--after", type=float, default=2.0, help="seconds played after a first change")
    p.add_argument("--out")
    args = p.parse_args()
    if args.table:
        return table([r for f in args.files for r in csv.DictReader(open(f))])
    rows = [r | {"cause": "", "enough": ""} for r in csv.DictReader(open(args.files[0]))]
    chosen = {(c.path, c.decoder): c for c in choose.cases(*args.files[1:3])}
    todo = [(r, chosen[r["path"], r["decoder"]], args.files[1], args.after) for r in rows if r["verdict"] != "right"]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        for (r, *_), (why, enough) in zip(todo, pool.map(safe, todo)):
            r["cause"], r["enough"] = why, enough
    with open(args.out or os.devnull, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        if r["cause"]:
            print("CAUSE", r["path"], r["decoder"], r["cause"], r["enough"], sep="\t")
    table(rows)


if __name__ == "__main__":
    main()
