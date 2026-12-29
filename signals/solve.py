# SPDX-License-Identifier: Apache-2.0
"""finds wires and rate of a recording whose protocol other people name, with decoders of sigrok and never with our chip

python3 signals/solve.py dumps sigrok-test --part 1/8       # tries this on recordings whose wires are known
"""

import argparse
import concurrent.futures
import itertools
import os
import pathlib

import numpy

import choose
import judge
import records

RATES = {
    "uart": [300, 600, 1200, 2400, 4800, 9600, 10400, 14400, 19200, 28800, 31250, 38400, 57600, 74880, 100000, 115200, 125000, 128000,
             230400, 250000, 256000, 460800, 500000, 576000, 921600, 1000000, 1500000, 2000000, 3000000],
    "can": [10000, 20000, 33333, 50000, 83333, 95238, 100000, 125000, 250000, 500000, 800000, 1000000],
    "usb": [1500000, 12000000],
}
ROLES = {"i2c": ("scl", "sda"), "swd": ("swclk", "swdio"), "ps2": ("clk", "data"), "jtag": ("tck", "tms", "tdi", "tdo"),
         "usb": ("dp", "dm")}


def edges(levels, wire):
    level = levels >> wire & 1
    return numpy.flatnonzero(level[1:] != level[:-1]) + 1


def bits(levels, wire, rate, known):
    """rates which fit pulses of a wire without a clock, a known one if one is within 3 percent"""
    runs = numpy.diff(edges(levels, wire)).astype(float)
    if len(runs) < 8:
        return []
    out, short = [], numpy.sort(runs)[len(runs) // 20]
    for part in (1, 2, 3):
        t = numpy.median(runs[runs < 1.5 * short]) / part
        for _ in range(4):
            n = numpy.round(runs / t)
            some = (n > 0) & (n <= 10)
            if not some.any():
                break
            t = (runs[some] * n[some]).sum() / (n[some] ** 2).sum()
        else:
            if numpy.mean(numpy.abs(runs[some] / t - n[some]) < .3) > .9:
                near = min(known, key=lambda r: abs(r * t / rate - 1))
                out.append(near if abs(near * t / rate - 1) < .03 else round(rate / t))
    return list(dict.fromkeys(out))


def sampled(levels, clk, cs, data):
    """clock level at rest, and whether data moves on a rising edge, so somebody samples on a fall"""
    low = (levels >> cs & 1) == 0
    clock = edges(levels, clk)
    clock = clock[low[clock]]
    if len(clock) < 16:
        return None
    up = levels[clock] >> clk & 1
    votes = []
    for wire in data:
        move = edges(levels, wire)
        move = move[low[move] & (move > clock[0]) & (move < clock[-1])]
        after = numpy.searchsorted(clock, move)
        near = numpy.where(move - clock[after - 1] <= clock[after] - move, after - 1, after)
        votes += list(up[near])
    first = numpy.flatnonzero(numpy.diff(numpy.concatenate([[-10 ** 9], clock])) > 4 * numpy.median(numpy.diff(clock)))
    idle = 1 - round(float(numpy.mean(up[first])))
    if len(votes) < 4 or .2 < numpy.mean(votes) < .8:
        return None
    return idle, bool(round(float(numpy.mean(votes))))


def spi(levels, rate, at):
    """selects and clocks by how these move, unless names tell"""
    wires = [at[k] for k in ("cs", "clk") if k in at]
    free = [w for w in (at.get("any") or at.values()) if w not in wires]
    for cs, clk in [wires] if len(wires) == 2 else itertools.permutations(free, 2):
        clock = edges(levels, clk)
        low = levels[clock] >> cs & 1 == 0
        if len(clock) < max(16, 4 * len(edges(levels, cs))) or not len(edges(levels, cs)) or numpy.mean(low) < .95:
            continue
        data = {k: at[k] for k in ("mosi", "miso") if k in at} or \
            dict(zip(("mosi", "miso"), [w for w in free if w not in (cs, clk) and len(edges(levels, w))]))
        how = sampled(levels, clk, cs, data.values())
        if how:
            yield {"clk": clk, "cs": cs, **data}, {"cpol": how[0], "cpha": how[0] ^ how[1]}


def tries(kind, levels, rate, at):
    """wires and options worth a decoder, where at holds a wire for each role, or all wires as any"""
    free = at.get("any") or list(at.values())
    if kind == "spi":
        yield from spi(levels, rate, at)
    elif kind == "uart":
        for role, wire in enumerate(free):
            for baud, parity, flip in itertools.product(bits(levels, wire, rate, RATES["uart"]), ("none", "even", "odd"), ("no", "yes")):
                yield {f"wire{role}": wire}, {"baudrate": baud, "parity": parity, f"invert_wire{role}": flip}
    elif kind == "can":
        for wire in free:
            for baud in bits(levels, wire, rate, RATES["can"]):
                yield {"can_rx": wire}, {"nominal_bitrate": baud}
    else:
        options = {}
        if kind == "usb":
            speed = [r for w in free for r in bits(levels, w, rate, RATES["usb"]) if r in RATES["usb"]]
            options = {"signalling": "low-speed" if 1500000 in speed else "full-speed"}
        roles = [r for r in ROLES[kind] if r in at] or ROLES[kind]
        for wires in [[at[r] for r in roles]] if "any" not in at else itertools.permutations(free, len(roles)):
            yield dict(zip(roles, wires)), options


def solve(kind, levels, rate, at):
    """best of all tries as wires, options, words, complaints and words of the next best one with other wires"""
    found = []
    for wires, options in tries(kind, levels, rate, at):
        sent, bad = judge.sent(kind, levels, rate, wires, options)
        words = max(map(len, sent.values()), default=0)
        if words and bad * 10 <= words:
            found.append((words - bad, wires, options, words, bad))
    found.sort(key=lambda f: -f[0])
    if not found:
        return None
    others = [f[0] for f in found if f[1] != found[0][1]]
    return *found[0][1:], max(others, default=0)


def known(job):
    root, case = job
    try:
        record = records.Record(pathlib.Path(root, case.path))
        wires = sorted(set(case.wires.values()))
        levels = record.window(wires, 2e-3, 2.0)
        if not record.rate or not len(levels) or len(wires) > 4 or choose.MADE.search(case.path):
            return case, "left out", None
        at = {"any": list(range(len(wires)))}
        got = solve(case.kind, levels, record.rate, at)
        want = {r: wires.index(w) for r, w in case.wires.items()}
        if not got:
            return case, "none", None
        same = set(got[0].values()) <= set(want.values()) if case.kind in ("uart", "can") else \
            all(want.get(r, w) == w or r in ("mosi", "miso", "tdi") for r, w in got[0].items())
        if case.bits() and case.kind != "usb":
            same = same and abs(next(v for k, v in got[1].items() if "rate" in k) / case.bits() - 1) < .03
        if case.kind == "spi":
            o = case.options
            same = same and (got[1]["cpol"] ^ got[1]["cpha"]) == (o.get("cpol", "0") != o.get("cpha", "0"))
        return case, "same" if same else "other", got
    except Exception as e:
        return case, f"failed {type(e).__name__} {e}"[:90], None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs=2)
    p.add_argument("--part", default="1/1")
    args = p.parse_args()
    part, parts = map(int, args.part.split("/"))
    cases = [c for c in choose.cases(*args.files) if c.decoder in choose.KINDS][part - 1::parts]
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        for case, how, got in pool.map(known, [(args.files[0], c) for c in cases]):
            print("KNOWN", how, case.kind, case.path, case.wires, case.options, got and got[:5], sep=" | ")


if __name__ == "__main__":
    main()
