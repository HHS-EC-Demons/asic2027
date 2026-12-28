# SPDX-License-Identifier: Apache-2.0
"""what frames of an spi and messages of an i2c in a recording look like to programs/nine.s"""

import collections

import numpy


def moves(levels):
    """samples at which some wire changes, with levels before and after"""
    at = numpy.flatnonzero(levels[1:] != levels[:-1])
    return list(zip((at + 1).tolist(), levels[at].tolist(), levels[at + 1].tolist()))


def near(good, need, rate, at):
    """least time which holds enough good ones, in ms, and changes of all wires in it"""
    if len(good) < need:
        return "", ""
    span, i = min((b[1] - a[0], i) for i, (a, b) in enumerate(zip(good, good[need - 1:])))
    a, b = good[i][0], good[i + need - 1][1]
    return round(span / rate * 1e3, 3), int(numpy.searchsorted(at, b) - numpy.searchsorted(at, a))


def fastest(edges, rate):
    """clock in MHz which nine of ten clocks stay below"""
    if len(edges) < 3:
        return 0
    gaps = numpy.sort(numpy.diff(edges))
    return round(rate / float(max(1, gaps[len(gaps) // 10])) / 1e6, 3)


def spi(levels, rate, roles, turned):
    cs, clk = 1 << roles["cs"], 1 << roles["clk"]
    data = [r for r in ("mosi", "miso") if r in roles]
    n, frames, now, edges, rest = collections.Counter(), [], None, [], None
    all_moves = moves(levels)
    for at, old, new in all_moves:
        if (old ^ new) & cs:
            if new & cs:
                if now:
                    frames.append((*now, at))
                n["clock moves with select"] += old & clk != new & clk
                now, rest = None, old & clk         # our program looks one clock before select rises
            else:
                n["falls"] += 1
                n["clock rests elsewhere"] += rest is not None and rest != old & clk
                now = [at, 0, {r: [] for r in data}, set()]
        elif (old ^ new) & clk and now:
            if bool(new & clk) != turned:
                now[1] += 1
                edges.append(at)
                for r in data:
                    now[2][r].append(old >> roles[r] & 1)
                    n["data moves with its clock"] += (old ^ new) >> roles[r] & 1
            else:
                for r in data:
                    if now[2][r] and len(now[2][r]) < 8 and now[2][r][-1] != old >> roles[r] & 1:
                        now[3].add(r)
    n["never low"] = int(not n["falls"])
    n["no clock"] = sum(not f[1] for f in frames)
    n["under 8 clocks"] = sum(0 < f[1] < 8 for f in frames)
    whole = [f for f in frames if f[1] >= 8]
    n["frames"] = len(whole)
    out = {}
    for r in data:
        equal = [f for f in whole if len(set(f[2][r][:7])) == 1]
        good = [(f[0], f[4]) for f in whole if len(set(f[2][r][:7])) > 1 and r not in f[3]]
        out[r] = {"good": len(good), "bits equal": len(equal), "data moves": sum(r in f[3] for f in whole),
                  "good in turn": turn(["" if f[1] < 8 or r in f[3] else "equal" if f in equal else "good" for f in frames])}
        out[r]["ms"], out[r]["changes"] = near(good, 3, rate, numpy.array([a for a, _, _ in all_moves]))
    best = max(out, key=lambda r: out[r]["good"])
    return collections.defaultdict(int, {**n, "wire": best, **out[best], "mhz": fastest(edges, rate), "sample ns": round(1e9 / rate, 1)})


def turn(frames):
    """most good frames with no broken one between, since a broken one ends a guess"""
    most = now = 0
    for f in frames:
        now = now + (f == "good") if f else 0
        most = max(most, now)
    return most


def i2c(levels, rate, roles, first=False):
    scl, sda = 1 << roles["scl"], 1 << roles["sda"]
    n, found, now, edges = collections.Counter(), [], None, []
    all_moves = moves(levels)
    for at, old, new in all_moves:
        moved = old ^ new
        if moved & scl and moved & sda:         # a sample is too long to show which one came first
            n["sda moves as scl falls" if old & scl else "sda moves as scl rises"] += 1
        if moved & sda and old & new & scl:
            if now and len(now[1]) % 9 not in (0, 1):
                n["sda moves in a byte"] += 1       # a clock is high as a stop or a start comes, so one bit more is fine
            if now:
                found.append((*now, at, "stop" if new & sda else "start"))
            now = None if new & sda else [at, []]
        elif moved & scl and new & scl:
            edges.append(at)
            if now:
                now[1].append(int(bool(new & sda)))
    n["messages"] = len(found)
    good = []                                   # begin, end and answered bytes after an address
    for begin, bits, end, how in found:
        if len(bits) < 9:
            n["under 9 clocks"] += 1
            continue
        address, silent, more = int("".join(map(str, bits[:7])), 2), bits[8], [bits[i] for i in range(17, len(bits), 9)]
        n["no answer"] += silent
        n["address below 8"] += address < 8
        n["nothing after an address"] += not silent and not more
        if not silent and (address and more if first else address >= 8):
            good.append((begin, end, more.count(0)))
    at = numpy.array([a for a, _, _ in all_moves])
    out = {**n, "good": len(good)}
    if first:
        out["enough"] = len(good) >= 3
        out["ms"], out["changes"] = near([g[:2] for g in good], 3, rate, at)
    else:                                       # answered bytes and message ends count together, and an end comes last
        spans = []
        for i in range(len(good)):
            count = -1
            for begin, end, more in good[i:]:
                count += more + 1
                if count >= 2:
                    spans.append((good[i][0], end))
                    break
        out["enough"] = bool(spans)
        out["ms"], out["changes"] = near(spans, 1, rate, at)
    return collections.defaultdict(int, {**out, "mhz": fastest(edges, rate), "sample ns": round(1e9 / rate, 1)})


def why_spi(f, first=False):
    """first reason which is enough on its own"""
    if f["frames"] < 3:
        return "fewer than 3 frames or messages"
    if f["good"] + f["data moves"] < 3:
        return "first 7 bits all equal"
    if f["good"] < 3:
        return "data moves while its clock holds"
    if f["good in turn"] < 3:
        return "a frame under 8 clocks between good ones"
    if first and f["clock moves with select"] * 4 > f["frames"]:
        return "select rises with a last clock edge"
    return "clock over 10 MHz" if f["mhz"] > 10 else "good ones over 100 ms apart" if f["ms"] > 100 else ""


def why_i2c(f):
    if not f["enough"]:
        if f["address below 8"] * 2 > f["messages"]:
            return "an address below 8"
        if f["messages"] < 3:
            return "fewer than 3 frames or messages"
        return "no device answers" if f["no answer"] else "no byte after an address"
    return "sda moves inside a byte" if f["sda moves in a byte"] else "good ones over 100 ms apart" if f["ms"] > 100 else ""


def crowded(levels, rate):
    """changes in a first pass of 20 ms, since a tape which holds 511 is full before a right round comes"""
    at = numpy.flatnonzero(levels[1:] != levels[:-1])
    return int(numpy.searchsorted(at, at[0] + .02 * rate)) if len(at) else 0


def runs(levels, bit, rate, most=60):
    """first levels of a wire, each with its length in microseconds"""
    wire = levels >> bit & 1
    at = numpy.flatnonzero(wire[1:] != wire[:-1]) + 1
    ends = [0, *at.tolist()][:most]
    return " ".join(f"{int(wire[a])}x{(b - a) / rate * 1e6:.3g}" for a, b in zip(ends, ends[1:]))
