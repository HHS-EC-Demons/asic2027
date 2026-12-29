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
    "uart": [300, 600, 1200, 2400, 4800, 7812, 9600, 10400, 14400, 19200, 28800, 31250, 38400, 57600, 74880, 100000, 115200, 125000, 128000,
             230400, 250000, 256000, 460800, 500000, 576000, 921600, 1000000, 1500000, 2000000, 3000000],
    "can": [10000, 20000, 33333, 50000, 83333, 95238, 100000, 125000, 250000, 500000, 800000, 1000000],
    "usb": [1500000, 12000000],
}
ROLES = {"i2c": ("scl", "sda"), "swd": ("swclk", "swdio"), "ps2": ("clk", "data"), "jtag": ("tck", "tms", "tdi", "tdo"),
         "usb": ("dp", "dm")}


def edges(levels, wire):
    level = levels >> wire & 1
    return numpy.flatnonzero(level[1:] != level[:-1]) + 1


def thin(levels, rate, wires):
    """fewer samples for a decoder, but twelve or more in a short pulse"""
    pulses = numpy.concatenate([numpy.diff(edges(levels, w)) for w in wires] or [[]])
    step = max(1, int(numpy.sort(pulses)[len(pulses) // 50] // 12)) if len(pulses) else 1
    return numpy.ascontiguousarray(levels[::step]), rate / step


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


def rivals(kind, one, two):
    """false if two tries give one name, where a rate may differ by 5 percent"""
    (at, how), (to, so) = one, two
    if kind == "spi":
        return (at["clk"], at["cs"]) != (to["clk"], to["cs"])
    if kind not in ("uart", "can"):
        return at != to
    if at != to:                        # another wire of a line without a clock says nothing about this one
        return False
    rate = "baudrate" if kind == "uart" else "nominal_bitrate"
    flip = [next((v for k, v in o.items() if k.startswith("invert_")), "") for o in (how, so)]
    return abs(how[rate] / so[rate] - 1) > .05 or flip[0] != flip[1]


def odd(levels, rate, wires, options):
    """what levels of a line without a clock say against a rate, since each lasts whole bits"""
    bits = numpy.diff(edges(levels, *wires.values())) / rate * (options.get("baudrate") or options.get("nominal_bitrate"))
    if numpy.mean(bits < .6) > .05:                 # some lines change to a higher rate
        return "levels shorter than a bit"
    if numpy.mean(bits < 1.4) < .05:                # one word reads as two or three at a higher rate
        return "no level of one bit"
    return ""


def doubt(kind, options, words, bad, beside, against):
    """why nobody can trust a best try, or nothing"""
    score = words - 20 * bad
    if score <= 0:
        return "too many complaints"
    if 2 * beside >= score:
        return "two tries fit"
    rate = options.get("baudrate") or options.get("nominal_bitrate")
    if rate and rate not in RATES[kind]:            # seven bits read as eight at a lower rate
        return "a rate nobody uses"
    return against


def solve(kind, levels, rate, at):
    """best of all tries as wires, options, words, complaints, score of a next best try with another name and what levels say

    a word counts one and a complaint costs twenty, since a wrong rate gives many words and many complaints"""
    found = []
    for wires, options in tries(kind, levels, rate, at):
        sent, bad = judge.sent(kind, levels, rate, wires, options)
        words = max(map(len, sent.values()), default=0)
        if words and bad * 10 <= words:
            found.append((words - 20 * bad, wires, options, words, bad))
    found.sort(key=lambda f: -f[0])
    if not found:
        return None
    _, wires, options, words, bad = found[0]
    others = [f[0] for f in found if rivals(kind, f[1:3], (wires, options))]
    against = odd(levels, rate, wires, options) if kind in ("uart", "can") else ""
    if kind == "uart":
        wires, options = both(levels, rate, wires, options, at)
    if kind == "spi":
        turned = {**options, "cpha": 1 - options["cpha"]}
        if judge.sent(kind, levels, rate, wires, turned) == judge.sent(kind, levels, rate, wires, options):
            options = {**options, "edges": "both"}
    return wires, options, words, bad, max(others, default=0), against


def both(levels, rate, wires, options, at):
    """a second wire of a uart, if this one reads well at same rate"""
    keep = {k: v for k, v in options.items() if not k.startswith("invert_")}
    wires, options = dict(wires), dict(options)
    for wire in at.get("any") or list(at.values()):
        if wire in wires.values() or not len(edges(levels, wire)):
            continue
        role, best = f"wire{len(wires)}", None
        for flip in ("no", "yes"):
            sent, bad = judge.sent("uart", levels, rate, {role: wire}, {**keep, f"invert_{role}": flip})
            words = len(sent[role])
            if words and bad * 10 <= words and (not best or words - 20 * bad > best[0]):
                best = words - 20 * bad, flip
        if best:
            wires[role], options[f"invert_{role}"] = wire, best[1]
    return wires, options


def known(job):
    root, case = job
    try:
        record = records.Record(pathlib.Path(root, case.path))
        wires = sorted(set(case.wires.values()))
        levels = record.window(wires, 2e-3, 2.0)
        if not record.rate or not len(levels) or len(wires) > 4 or choose.MADE.search(case.path):
            return case, "left out", None
        moving = [i for i in range(len(wires)) if len(edges(levels, i))]
        got = solve(case.kind, *thin(levels, record.rate, moving), {"any": moving})
        want = {r: wires.index(w) for r, w in case.wires.items()}
        if not got:
            return case, "none", None
        same = set(got[0].values()) <= set(want.values()) if case.kind in ("uart", "can") else \
            all(want.get(r, w) == w or r in ("mosi", "miso", "tdi") for r, w in got[0].items())
        if case.bits() and case.kind != "usb":
            same = same and abs(next(v for k, v in got[1].items() if "rate" in k) / case.bits() - 1) < .03
        if case.kind == "spi" and got[1].get("edges") != "both":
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
            print("KNOWN", how, got and doubt(case.kind, *got[1:]) or "", case.kind, case.path, case.wires, case.options, got, sep=" | ")


if __name__ == "__main__":
    main()
