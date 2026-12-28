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
    "a can fd frame": "a reader for this format",
    "a first can frame with an id of 29 bits": "a reader for long ids",
    "no select wire goes low": "a round without a select wire",
    "select rises with a last clock edge": "a look at a clock after select rose",
    "a rate of 12 Mbit/s": "a program for full speed only",
    "a false name came first": "stricter checks in a round",
    "too few frames or messages": "a lower need, but then false names come first more often",
    "too few bytes with a lone bit": "a lower need, but then false names come first more often",
    "no id read after a reset": "a name without an id, but then other clocked traffic passes",
    "first 7 bits all equal": "a look at more bits of a frame",
    "data moves while its clock holds": "a reader which allows this",
    "a frame under 8 clocks between good ones": "a reader which skips such a frame",
    "no device answers": "a name without an answer, but then other clocked traffic passes",
    "an address below 8": "a name for a reserved address",
    "no byte after an address": "a name from addresses alone",
    "sda moves inside a byte": "a reader which allows this",
    "sda moves as scl rises": "a reader which allows this",
    "a message under 9 clocks": "a reader which skips such a message",
    "a repeated start hides a next message": "a reader which goes on from a repeated start",
    "clock over 10 MHz": "a faster reader",
    "good ones over 511 changes apart": "a lower need, or a longer tape on a chip",
    "good ones further apart than a round lasts": "longer rounds",
    "over 511 changes before a right round": "a longer tape on a chip, or more rounds side by side",
    "rounds for a rate this slow come too seldom": "more rounds side by side",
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
TOO_FEW = {"uart": "too few bytes with a lone bit", "jtag": "no id read after a reset"}


def turns(byte):
    """where a bit differs from its next one"""
    return tuple((byte >> i ^ byte >> i + 1) & 1 for i in range(7))


def alone(byte, first):
    """true if a rate shows in a byte, as one bit differs from both beside it, but this byte does not look like a clock"""
    n = turns(byte)
    clocks = [(1,) * 7] if first else [(1,) * 7, (1, 1, 1, 1, 0, 0, 0), (1, 1, 0, 0, 0, 0, 0)]
    return any(a and b for a, b in zip(n, n[1:])) and n not in clocks


def known(case, first):
    """true if our program has a round for this uart"""
    rates = readers.Nine.rates["uart"] + ([] if first else readers.Nine.rare)
    bits = int(case.options.get("data_bits", 8)) + (case.options.get("parity", "none") not in ("none", "ignore"))
    return bits == 8, any(abs(r - case.bits()) < .03 * r for r in rates)


def counted(case, levels, rate, at, first):
    """most good bytes of a uart which come without a broken one between, or good ones of any other protocol, its need, and ms on tape"""
    if case.kind == "uart":
        most, need, span = 0, 16 if case.bits() >= 250000 else 8, []
        moves = numpy.flatnonzero(levels[1:] != levels[:-1]) + 1
        for role, wire in at.items():
            options = {k: v for k, v in case.options.items() if k == "baudrate"}
            options |= {"rx": wire, "invert_rx": case.options.get(f"invert_{role}", "no"), "format": "hex"}
            now, last = [], None
            for c, text in judge.sigrok(levels, rate, judge.called("uart", {}, options), "uart=rx-data:rx-warning"):
                if c != "rx-data":
                    now, last = [], None
                    continue
                byte = judge.word(text)
                shape = byte if first else turns(byte)
                if alone(byte, first) and shape != last:
                    now, last = [*now, (byte.at, byte.at + 10 * rate / case.bits())], shape
                    most = max(most, len(now))
                    if len(now) >= need:
                        span.append(facts.taped(now[-need:], need, rate, moves))
        return most, need, min(span, default="")
    words = judge.sent(case.kind, levels, rate, at, case.options)[0]["any"]
    if case.kind == "ps2":
        return len(words), 2, ""
    if case.kind == "usb":
        return sum(isinstance(w, int) and w >> 15 for w in words), 1, ""
    if case.kind == "jtag":             # low half first, and today an id does not end in zeros
        return sum(first or high != 0 for high in words[1::2]), 1, ""
    said = [c for c, _ in judge.sigrok(levels, rate, judge.called("swd", at, {}), "swd=reset:data")]
    return len(words) // 2, 1 if "data" in said and "reset" in said[:said.index("data")] else 4, ""


def holds(case, levels, rate, first):
    """true if a recording holds what docs/protocols.md needs before a name, then what it holds, and a cause against a name"""
    at, why = {role: i for i, role in enumerate(case.wires)}, ""
    need = facts.FIRST if first else facts.NOW
    if case.kind == "spi":
        found = facts.spi(levels, rate, at, case.options.get("cpol", "0") != case.options.get("cpha", "0"), need)
        enough, why = found["good in turn"] >= facts.NOW["frames"], facts.why_spi(found, need)
    elif case.kind == "i2c":
        found = facts.i2c(levels, rate, at, need)
        enough, why = facts.i2c(levels, rate, at)["enough"], facts.why_i2c(found)
        del found["enough"]
    elif case.kind == "can":
        ids = [w for w in judge.can(levels, rate, at, case.options)[0]["any"] if isinstance(w, str) or w >> 15]
        long = sum(isinstance(w, str) for w in ids)
        found, enough = {"ids of 11 bits": len(ids) - long, "ids of 29 bits": long}, bool(ids)
        if "can_fd" in case.path:
            enough, why, found = False, "a can fd frame", {}
        elif first and ids and isinstance(ids[0], str):
            why = "a first can frame with an id of 29 bits"
    else:
        good, need, ms = counted(case, levels, rate, at, first)
        found, enough = {"good": good, "needed": need, "tape ms": "" if first else ms}, good >= need
        why = "" if enough else TOO_FEW.get(case.kind, "")
    slow = case.kind == "uart" and case.bits() < 9000
    if not why:
        why = facts.tape(found, int((levels[1:] != levels[:-1]).sum()), 0 if first or slow else facts.longest(case.kind, case.bits()))
    if slow and enough and why in ("", "over 511 changes before a right round"):     # our program hears these rates live
        why = "rounds for a rate this slow come too seldom"
    return enough, ", ".join(f"{k} {v}" for k, v in found.items() if v or k in ("good", "falls", "frames", "messages")), why


def cause(row, case, root, after, first):
    """if a recording holds enough for a name, why it has no right one, what it holds, and its first levels"""
    if row["group"]:
        return "", LEFT_OUT.get(row["group"], row["group"]), "", ""
    wrong = row["verdict"] == "wrong"
    why = {"other protocols": "a protocol outside our list", "usb full speed": "a rate of 12 Mbit/s",
           "spi without a low select": "no select wire goes low"}.get(row["row"], "")
    if case.kind == "uart" and not why and not all(known(case, first)):
        why = "a rate outside our list" if known(case, first)[0] else "a word of 7 or 9 bits"
    enough = found = shown = ""
    if wrong or not why:
        record = records.Record(pathlib.Path(root, case.path))
        levels = record.window(list(case.wires.values()), replay.BEFORE, after)
    if not why:
        enough, found, why = holds(case, levels, record.rate, first)
        why = why or "enough words but no name"
        enough = "yes" if enough else "no"
    if row["verdict"] == "right":
        return enough, "", found, ""
    if wrong or why == "enough words but no name":
        at = numpy.flatnonzero(levels[1:] != levels[:-1])
        shown = "; ".join([f"{len(at)} changes in {(at[-1] - at[0]) / record.rate * 1e3:.4g} ms"]
                          + [f"{role} {facts.runs(levels, i, record.rate)}" for i, role in enumerate(case.wires)])
    return enough, "a false name came first" if wrong else why, found, shown


def safe(job):
    try:
        return cause(*job)
    except Exception as e:
        return "", "enough words but no name", f"{type(e).__name__} {e}"[:80], ""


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
            print(r["path"], r["truth"], r["found"], r["seconds"], sep=", ")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+")
    p.add_argument("--table", action="store_true")
    p.add_argument("--first", action="store_true", help="needs of our first version, with fewer rates and no long ids")
    p.add_argument("--after", type=float, default=2.0, help="seconds played after a first change")
    p.add_argument("--out")
    args = p.parse_args()
    if args.table:
        return table([r for f in args.files for r in csv.DictReader(open(f))])
    rows = [r | {"enough": "", "cause": "", "found": ""} for r in csv.DictReader(open(args.files[0]))]
    chosen = {(c.path, c.decoder): c for c in choose.cases(*args.files[1:3])}
    todo = [(r, chosen[r["path"], r["decoder"]], args.files[1], args.after, args.first) for r in rows]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        for (r, *_), (r["enough"], r["cause"], r["found"], shown) in zip(todo, pool.map(safe, todo)):
            if shown:
                print("LEVELS", r["path"], r["decoder"], r["cause"], shown, sep="\t")
    with open(args.out or os.devnull, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        if r["cause"]:
            print("CAUSE", r["path"], r["decoder"], r["cause"], r["found"], sep="\t")
    table(rows)


if __name__ == "__main__":
    main()
