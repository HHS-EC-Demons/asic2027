# SPDX-License-Identifier: Apache-2.0
"""plays recordings to programs which know their protocol, wires and rate, and counts where ours hear all words of sigrok

python3 signals/known.py dumps sigrok-test --part 1/4 --out known1.csv
python3 signals/known.py --table known*.csv --theirs results.json
"""

import argparse
import collections
import concurrent.futures
import csv
import dataclasses
import json
import os
import pathlib
import re
import sys
import traceback

import numpy

import choose
import judge
import readers
import records
import replay
from replay import CLK, asm

CRC15 = [[0xA0, 2, 0x4CD1, 0]]
DARK = 10e-3                        # seconds a remote is quiet before a recording, as ours need 3 ms of dark before a message
FIELDS = "path decoder program group slow messages missing wrong extra early seconds clocks sample_ns clock_mhz together note".split()


@dataclasses.dataclass
class Play:
    """a program, a wire or a level for each pad, what sigrok hears, and how to read words of queue 1 in same form"""
    program: str
    pads: dict
    want: list
    read: object
    defs: dict = dataclasses.field(default_factory=dict)
    edits: tuple = ()
    frames: list = dataclasses.field(default_factory=list)
    dark: float = 0


def number(text):
    """a number at an end of a text, in hex after 0x"""
    return int(text.split("0x")[-1], 16) if "0x" in text else int(re.findall(r"\d+", text)[0])


def heard(case, levels, rate, at, shown, **more):
    """what a sigrok decoder with options of this case says, only these classes"""
    name = case.decoder
    return judge.sigrok(levels, rate, judge.called(name, at, case.options | more), f"{name}={shown}")


def uart(case, levels, rate, at):
    o = case.options
    bits, parity = int(o.get("data_bits", 8)), o.get("parity", "none")
    keep = {k: v for k, v in o.items() if k in ("baudrate", "data_bits", "parity", "stop_bits")}
    kind = {"none": 1, "ignore": 1, "zero": 4, "one": 5, "even": 6, "odd": 7}[parity]
    for role, wire in at.items():
        turned = o.get(f"invert_{role}") == "yes"
        call = judge.called("uart", {"rx": wire}, {**keep, "invert_rx": "yes" if turned else "no", "format": "hex"})
        want = [int(t, 16) for _, t in judge.sigrok(levels, rate, call, "uart=rx-data")]
        yield Play("programs/uart_any_rx.s", {"ui0": role}, want,
                   lambda words: [0 if w == 0xA000 else w & (1 << bits) - 1 for w in words],
                   {"BIT": round(CLK / case.bits()), "BITS": bits, "PAR": kind},
                   (("mode lsb", "mode lsb inv_in inv_ck"),) if turned else ())


def i2c(case, levels, rate, at):
    want = judge.i2c(levels, rate, at, {})[0]["sda"]
    yield Play("signals/i2c_tap.s", {"uio0": "scl", "uio1": "sda"}, want, lambda words: [w >> 15 << 9 | w & 0x1FF for w in words])


def spi(case, levels, rate, at):
    o = case.options
    turned = o.get("cpol", "0") != o.get("cpha", "0")
    edits = (("guard tape0 high", "guard tape0 low"), ("do 1 { fall: }", "do 1 { rise: }")) if o.get("cs_polarity") == "active-high" else ()
    speed = 4 if quality(case, levels, rate, at).get("clock_mhz", 0) <= 5 else 2
    for role, want in judge.spi(levels, rate, at, o)[0].items():
        yield Play("signals/spi_tap.s", {"uio0": "cs" if "cs" in at else 0, "uio1": "clk", "uio2": role}, want, list,
                   {"EDGE": 2 * turned, "SPEED": speed}, edits)


def can(case, levels, rate, at):
    def read(words):
        out, words = [], collections.deque(words)
        while words:
            head = words.popleft()
            n = 1 + (head >> 5 & 1) + (0 if head & 16 else min(head & 15, 8))
            one = [words.popleft() for _ in range(min(n, len(words)))]
            if head & 32 and len(one) > 1:
                out.append(f"long id {one[0] << 16 | one[1]}")
            elif one:
                out.append(0x8000 | one[0])
            out += one[1 + (head >> 5 & 1):]
        return out
    yield Play("programs/can.s", {"ui0": "can_rx"}, judge.can(levels, rate, at, case.options)[0]["any"], read,
               {"BIT": round(CLK / case.bits())}, frames=CRC15)


def usb(case, levels, rate, at):
    yield Play("signals/usb_tap.s", {"uio0": "dp", "uio1": "dm"}, judge.usb(levels, rate, at, case.options)[0]["any"], readers.usb)


def ps2(case, levels, rate, at):
    yield Play("programs/ps2_host.s", {"uio2": "clk", "uio3": "data"}, judge.ps2(levels, rate, at, case.options)[0]["any"],
               lambda words: [w & 0xFF for w in words if w < 0x200])


def nec(case, levels, rate, at):
    want, now = [], {}
    wide = "yes" if "/extended/" in case.path else "no"
    for c, text in heard(case, levels, rate, at, "addr:cmd:cmd-inv:repeat-code", extended=wide):
        if c == "repeat-code":
            want.append("repeat")
        elif c == "cmd-inv":
            want.append("{addr:x} {cmd:x}".format(**now))
        else:
            now[c] = number(text)

    def read(words):
        out, words = [], iter(words)
        for w in words:
            out.append("repeat" if w == 0x100 else f"{next(words, 0):x} {w:x}")
        return out
    yield Play("programs/nec_rx.s", {"ui0": "ir"}, want, read, dark=DARK)


def rc5(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "togglebit-0:togglebit-1:address:command"):
        now[c[:9]] = number(text)
        if c == "command":
            want.append(f"{now['togglebit']} {now['address']} {now['command']}")
    yield Play("programs/rc5_rx.s", {"ui0": "ir"}, want, lambda words: [f"{w >> 11 & 1} {w >> 6 & 31} {w & 63}" for w in words], dark=DARK)


def rc6(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "field:togglebit:address:command"):
        now[c] = int(text.split()[-1], 16)
        if c == "command":
            want.append("{field} {togglebit} {address:x} {command:x}".format(**now))

    def read(words):
        out, words = [], iter(words)
        for head in words:
            a, b = next(words, 0), next(words, 0) if head >> 1 == 6 else None
            out.append(f"{head >> 1} {head & 1} " + (f"{a >> 8:x} {a & 255:x}" if b is None else f"{a:x} {b:x}"))
        return out
    yield Play("signals/rc6_tap.s", {"ui0": "ir"}, want, read, dark=DARK)


def sirc(case, levels, rate, at):
    want, now = [], {}
    for c, text in heard(case, levels, rate, at, "command:address:extended:remote"):
        if c == "remote":
            want.append(" ".join(f"{now[k]:x}" for k in ("command", "address", "extended") if k in now))
            now = {}
        else:
            now[c] = number(text)

    def read(words):
        out, words = [], iter(words)
        for n in words:
            v = next(words, 0) | (next(words, 0) << 16 if n > 16 else 0)
            parts = [v & 127, v >> 7 & 31, v >> 12] if n == 20 else [v & 127, v >> 7]
            out.append(" ".join(f"{p:x}" for p in parts))
        return out
    yield Play("programs/sirc_rx.s", {"ui0": "ir"}, want, read, dark=DARK)


def em4100(case, levels, rate, at):
    want = [text.split()[-1] for _, text in heard(case, levels, rate, at, "tag")]

    def read(words):
        found = [words[i:i + 4] for i in range(len(words) - 3)]
        return [f"{a:02X}{b:04X}{c:04X}" for a, b, c, end in found if end == 0x100 and a < 256]
    edits = (("        mode\n", "        mode inv_in inv_ck\n"), ("mode inv_in limit", "mode limit"))
    yield Play("programs/em4100_read.s", {"ui0": "data"}, want, read, {"BIT": 480 * int(case.options.get("datarate", 64))},
               edits if case.options.get("polarity", "active-high") == "active-high" else ())       # a 1 is high then low


def caliper(case, levels, rate, at):
    want = [text for _, text in heard(case, levels, rate, at, "measurement", changes="no")]

    def read(words):
        out = []
        for v, more in zip(words[::2], words[1::2]):
            v = -v if more >> 4 & 1 else v
            out.append(f"{v / 2000}in" if more >> 7 & 1 else f"{v / 100}mm")
        return out
    yield Play("programs/caliper_rx.s", {"ui0": "clk", "ui1": "data"}, want, read)


def wiegand(case, levels, rate, at):
    want = [m[0] for _, text in heard(case, levels, rate, at, "state") for m in [re.match(r"\d+ bits [01]+", text)] if m]

    def read(words):
        out, bits = [], ""
        for w in words:
            if w & 0x100:
                out.append(f"{w & 0xFF} bits {bits}")
                bits = ""
            else:
                bits += str(w & 1)
        return out
    yield Play("signals/wiegand_tap.s", {"ui0": "d0", "ui1": "d1"}, want, read)


def miller(case, levels, rate, at):
    want = [text for _, text in heard(case, levels, rate, at, "bitstring") if set(text) <= {"0", "1"}]

    def read(words):
        out, now = [], ""
        for w in words:
            if w & 0x8000:
                out.append(now + "".join(str(w >> i & 1) for i in range(w >> 8 & 15)))
                now = ""
            else:
                odd = 1 ^ bin(w & 0xFF).count("1") & 1 ^ w >> 8 & 1
                now += "".join(str(w >> i & 1) for i in range(8)) + str(odd)
        return out
    yield Play("programs/miller_rx.s", {"ui0": "data"}, want, read)


def qi(case, levels, rate, at):
    want = [int(text, 16) for _, text in heard(case, levels, rate, at, "byte-data")]

    def read(words):
        out, check = [], 0
        for w in words:
            if w < 0x100:
                out.append(w)
                check ^= w
            else:
                out += [check] if w == 0x100 else []
                check = 0
        return out
    yield Play("programs/qi_charger.s", {"ui0": "qi"}, want, read)


def dsi(case, levels, rate, at):
    want = [int(text.split()[-1], 16) for _, text in heard(case, levels, rate, at, "raw") if text.startswith("Data")]
    yield Play("programs/dsi_gear.s", {"ui0": "dsi"}, want, lambda words: [w & 0xFF for w in words])


LISTEN = {"uart": uart, "i2c": i2c, "spi": spi, "can": can, "usb_signalling": usb, "ps2": ps2, "ir_nec": nec, "ir_rc5": rc5,
          "ir_rc6": rc6, "ir_sirc": sirc, "em4100": em4100, "caliper": caliper, "wiegand": wiegand, "miller": miller,
          "qi": qi, "dsi": dsi}


# names of Chameleon for decoders of sigrok
THEIRS = {"usb_ls": "usb_signalling", "i2c_target": "i2c", "spi_target": "spi", "dmx512": "uart"}


def quality(case, levels, rate, at):
    """how finely a recording was sampled, its clock, and which share of data edges comes in a sample of a clock edge"""
    out = {"sample_ns": round(1e9 / rate, 1)}
    if case.decoder in choose.CLOCKS:
        clock, moves = at[choose.CLOCKS[case.decoder]], levels[1:] ^ levels[:-1]
        edges = numpy.flatnonzero(moves >> clock & 1)
        data = moves & (0xFF & ~sum(1 << w for r, w in at.items() if w == clock or r == "cs")) != 0
        if len(edges) > 20:
            pulses = numpy.sort(numpy.diff(edges))
            out["clock_mhz"] = round(rate / 2e6 / float(pulses[len(pulses) // 10]), 3)
        out["together"] = round(float(data[edges].sum() / max(1, data.sum())), 3)
    return out


def pads(play, levels, rate, at):
    """clocks and levels of our pads as play.cpp reads these"""
    moved = numpy.concatenate([[0], numpy.flatnonzero(levels[1:] != levels[:-1]) + 1])
    seen = numpy.full(len(moved), 0xFF, "i8")
    for pad, wire in play.pads.items():
        level = numpy.full(len(moved), wire) if isinstance(wire, int) else levels[moved].astype("i8") >> at[wire] & 1
        bit = int(pad[-1]) + (0 if pad.startswith("uio") else 8)
        seen = seen & ~(1 << bit) | (level if bit < 8 else 1 - level) << bit
    clocks = (moved * (CLK / rate)).astype("u8")
    clocks[1:] += int(play.dark * CLK)
    return numpy.column_stack([clocks, seen])


def one(args, case):
    out = {"path": case.path, "decoder": case.decoder}
    record = records.Record(pathlib.Path(args.files[0], case.path))
    if not record.rate or record.rate < 1000 or not record.samples:
        return {**out, "group": "no rate"}
    if choose.MADE.search(case.path):
        return {**out, "group": "made by software"}
    if case.decoder == "can" and "can_fd" in case.path or case.kind == "usb" and case.bits() > 2e6:
        return {**out, "group": "no program of ours"}
    at = {role: i for i, role in enumerate(case.wires)}
    levels = record.window(list(case.wires.values()), replay.BEFORE, args.after * (1 if case.decoder in choose.KINDS else 3))
    end = int(len(levels) * CLK / record.rate)
    total, notes = collections.Counter(), []
    for play in LISTEN[case.decoder](case, levels, record.rate, at):
        text = (replay.HERE.parent / play.program).read_text()
        for old, new in play.edits:
            assert old in text, f"{play.program} has no {old}"
            text = text.replace(old, new)
        sent = replay.loaded(asm.assemble(text, play.program, play.defs), play.frames)
        waves = pads(play, levels, record.rate, at)
        words, _, clocks = replay.play(args, sent, waves, end + int((args.rest + play.dark) * CLK))
        got = play.read([w for _, w in words])
        total.update(messages=len(play.want), clocks=clocks, **judge.compare(play.want, got)._asdict())
        lost = [w for w in play.want if w not in got][:3]
        more = [w for w in got if w not in play.want][:3]
        notes += [f"sigrok {lost} ours {more}".replace(",", " ")] if lost or more else []
        out["program"] = play.program
    total.setdefault("messages", 0)
    if not total["messages"]:
        out["group"] = "sigrok finds nothing"
    return {**out, **total, **quality(case, levels, record.rate, at), "seconds": round(len(levels) / record.rate, 3),
            "slow": "yes" if replay.group(case, record, levels, {"any": [0]}, 0) else "", "note": " | ".join(notes)}


def safe(job):
    try:
        return one(*job)
    except Exception:
        return {"path": job[1].path, "decoder": job[1].decoder, "group": "failed", "note": traceback.format_exc()[-400:].replace("\n", " ")}


def whole(r):
    return not int(r["missing"] or 0) and not int(r["wrong"] or 0)


def table(rows, theirs):
    by = collections.defaultdict(list)
    for r in rows:
        if not r["group"]:
            by[r["decoder"], r["program"]].append(r)
    lines = []
    for (name, program), rs in sorted(by.items(), key=lambda i: (-len(i[1]), i[0])):
        fine = [r for r in rs if not r["slow"]]
        lines.append([name, program, len({choose.folder(r["path"]) for r in rs}), len(rs), sum(map(whole, rs)), len(fine), sum(map(whole, fine))]
                     + [sum(int(r[k] or 0) for r in rs) for k in ("messages", "missing", "wrong", "extra")])
    lines.append(["all", len({r["program"] for rs in by.values() for r in rs}), *(sum(n) for n in list(zip(*lines))[2:])])
    replay.grid(["protocol", "program", "devices", "recordings", "all heard", "sampled finely", "of these all heard",
                 "messages by sigrok", "missing", "wrong", "extra"], lines)
    print("left out", dict(collections.Counter(r["group"] for r in rows if r["group"])))
    if theirs:
        ours, lines = {(r["decoder"], r["path"]): r for rs in by.values() for r in rs}, []
        for name, found in theirs.items():
            both = [(ours[THEIRS.get(name, name), path], n) for path, n in found.items() if (THEIRS.get(name, name), path) in ours and n[2]]
            if both:
                lines.append([name, len(both), sum(whole(r) for r, _ in both), sum(n[1] >= n[2] for _, n in both)])
        replay.grid(["their program", "recordings of both", "all heard by ours", "all heard by theirs"],
                    lines + [["all", *(sum(n) for n in list(zip(*lines))[1:])]])
    for rs in by.values():
        for r in rs:
            if not whole(r):
                print("MISSED", r["path"], r["decoder"], *(r[k] for k in FIELDS[4:-1]), r["note"], sep="\t")
    for r in rows:
        if r["group"] == "failed":
            print("FAILED", r["path"], r["decoder"], r["note"], sep="\t")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*")
    p.add_argument("--table", action="store_true")
    p.add_argument("--theirs", help="results of Chameleon for its recordings")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(replay.HERE / "obj" / "kept"), help="folder with output of earlier plays")
    p.add_argument("--part", default="1/1")
    p.add_argument("--after", type=float, default=2.0, help="seconds played after a first change, or three times as many for slow protocols")
    p.add_argument("--rest", type=float, default=0.1, help="seconds in which wires stay as a recording left these")
    p.add_argument("--only", default="", help="part of a path or a decoder")
    p.add_argument("--out")
    args = p.parse_args()
    if args.table:
        theirs = json.loads(pathlib.Path(args.theirs).read_text()) if args.theirs else None
        return table([r for f in args.files for r in csv.DictReader(open(f))], theirs)
    chosen = [c for c in choose.cases(*args.files, LISTEN) if c.decoder in LISTEN and (args.only in c.path or args.only == c.decoder)]
    part, parts = map(int, args.part.split("/"))
    todo = sorted(chosen, key=lambda c: -replay.seconds(args, c))[part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(args.out or os.devnull, "w", newline="") as f:
        files = [csv.DictWriter(o, FIELDS, restval="", lineterminator="\n") for o in (f, sys.stdout)]
        files[0].writeheader()
        for out in pool.map(safe, [(args, c) for c in todo]):
            for file in files:
                file.writerow(out)
            sys.stdout.flush()


if __name__ == "__main__":
    main()
