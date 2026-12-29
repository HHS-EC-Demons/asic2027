# SPDX-License-Identifier: Apache-2.0
"""what frames of an spi and messages of an i2c in a recording look like to programs/nine.s"""

import collections

import numpy

# what a name needs at first and now, good frames of an spi, then messages of an i2c, or answered bytes and message ends together at an end or in a byte
FIRST = {"frames": 3, "messages": 3}
NOW = {"frames": 2, "in a byte": 8, "at an end": 3}
CUT = 131071 / 60e6         # seconds of a rest which our tape keeps


def longest(kind, baud=None):
    """ms of tape time in a longest round of our newest program, 512 ticks of its watch"""
    baud = baud or 0
    ticks = 6250 if kind in ("jtag", "swd") or 9600 <= baud <= 38400 and baud != 31250 else 1563 if baud in (31250, 250000, 500000) else 3125
    return 512 * ticks / 60e3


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


def taped(good, need, rate, at):
    """least ms of tape time which holds enough good ones, since a long rest is cut on tape"""
    if len(good) < need:
        return ""
    clock = numpy.concatenate([[0], numpy.cumsum(numpy.minimum(numpy.diff(at), CUT * rate))])
    when = [(clock[min(len(at) - 1, numpy.searchsorted(at, a))], clock[min(len(at) - 1, numpy.searchsorted(at, b))]) for a, b in good]
    return round(float(min(b[1] - a[0] for a, b in zip(when, when[need - 1:]))) / rate * 1e3, 3)


def fastest(edges, rate):
    """clock in MHz which nine of ten clocks stay below"""
    if len(edges) < 3:
        return 0
    gaps = numpy.sort(numpy.diff(edges))
    return round(rate / float(max(1, gaps[len(gaps) // 10])) / 1e6, 3)


def spi(levels, rate, roles, turned, need=NOW):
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
        at = numpy.array([a for a, _, _ in all_moves])
        out[r]["ms"], out[r]["changes"] = near(good, need["frames"], rate, at)
        if need is not FIRST:
            out[r]["tape ms"] = taped(good, need["frames"], rate, at)
    best = max(out, key=lambda r: out[r]["good"])
    return collections.defaultdict(int, {**n, "wire": best, **out[best], "mhz": fastest(edges, rate), "sample ns": round(1e9 / rate, 1)})


def turn(frames):
    """most good frames with no broken one between, since a broken one ends a guess"""
    most = now = 0
    for f in frames:
        now = now + (f == "good") if f else 0
        most = max(most, now)
    return most


def i2c(levels, rate, roles, need=NOW):
    scl, sda = 1 << roles["scl"], 1 << roles["sda"]
    n, found, now, edges = collections.Counter(), [], None, []
    all_moves = moves(levels)
    for at, old, new in all_moves:
        moved = old ^ new
        if moved & scl and moved & sda:         # a sample is too long to show which one came first
            n["sda moves as scl falls" if old & scl else "sda moves as scl rises"] += 1
            if now and new & scl:
                now[2].add("sda moves as scl rises")
        if moved & sda and old & new & scl:
            if now and len(now[1]) % 9 not in (0, 1):
                n["sda moves in a byte"] += 1       # a clock is high as a stop or a start comes, so one bit more is fine
                now[2].add("sda moves inside a byte")
            if now:
                found.append((*now, at, "stop" if new & sda else "start"))
            now = None if new & sda else [at, [], set()]
        elif moved & scl and new & scl:
            edges.append(at)
            if now:
                now[1].append((at, int(bool(new & sda))))
    n["messages"] = len(found)
    good, first, told = [], "messages" in need, []      # begin and end of a message, and when each answered byte after its address came
    for begin, clocks, faults, end, how in found + ([(*now, None, "cut")] if now else []):
        bits = [b for _, b in clocks]
        if len(bits) < 9:
            n["under 9 clocks"] += end is not None
            told.append(("a message under 9 clocks", how, 0))
            continue
        address, silent, more = int("".join(map(str, bits[:7])), 2), bits[8], range(17, len(bits), 9)
        n["no answer"] += silent
        n["address below 8"] += address < 8
        n["nothing after an address"] += not silent and not more
        answered = [clocks[i][0] for i in more if not bits[i] and any(bits[i - 8:i])]
        told.append((min(faults, default="") or ("an address below 8" if address < 8 else ""), how, -1 if silent else len(answered)))
        if not silent and (address and more and end if first else address >= 8):
            good.append((begin, end, answered))
    at = numpy.array([a for a, _, _ in all_moves])
    out = {**n, "good": len(good)}
    if first:
        spans = [(a[0], b[1]) for a, b in zip(good, good[need["messages"] - 1:])]
    else:
        spans = [(good[i][0], e) for i in range(len(good)) for e in [named(good[i:], need)] if e]
    out["enough"] = bool(spans)
    out["ms"], out["changes"] = near(spans, 1, rate, at)
    if not first:
        out["tape ms"], out["on tape"] = taped(spans, 1, rate, at), len(at) <= 511
        out["stops at"] = stops(told, need)
    return collections.defaultdict(int, {**out, "mhz": fastest(edges, rate), "sample ns": round(1e9 / rate, 1)})


def named(messages, need):
    """when answered bytes and message ends together are enough, which an end shows sooner than a byte"""
    count = 0
    for _, end, answered in messages:
        for at in answered:
            count += 1
            if count >= need.get("in a byte", 1 << 30):
                return at
        count += 1
        if count >= need["at an end"]:
            return end
    return None


def stops(told, need):
    """what ends a guess which hears all messages from a first one on, as our newest program does while its tape holds all of these"""
    count, hidden, skipped = 0, False, False
    for fault, how, answered in told:
        if hidden:                      # this start was an edge which ended a message before, so nobody sees one
            hidden, skipped = False, True
            continue
        if fault:
            return fault
        if answered < 0:                # nobody answered
            continue
        count += answered + (how != "cut")
        if answered >= need["in a byte"] or count >= need["at an end"] and how != "cut":
            return ""
        hidden = how == "start"
    return "a repeated start hides a next message" if skipped else "too few frames or messages"


def why_spi(f, need=NOW):
    """first reason which is enough on its own"""
    if f["never low"]:
        return "no select wire goes low"
    if f["frames"] < need["frames"]:
        return "too few frames or messages"
    if f["good"] + f["data moves"] < need["frames"]:
        return "first 7 bits all equal"
    if f["good"] < need["frames"]:
        return "data moves while its clock holds"
    if f["good in turn"] < need["frames"]:
        return "a frame under 8 clocks between good ones"
    if need is FIRST and f["clock moves with select"] * 4 > f["frames"]:
        return "select rises with a last clock edge"
    return "clock over 10 MHz" if f["mhz"] > 10 else ""


def why_i2c(f):
    if not f["enough"]:
        if f["address below 8"] * 2 > f["messages"]:
            return "an address below 8"
        if f["messages"] < 3:
            return "too few frames or messages"
        return "no device answers" if f["no answer"] else "no byte after an address"
    if f["on tape"]:
        return f["stops at"]
    return "sda moves inside a byte" if f["sda moves in a byte"] else ""


def tape(found, changes, most=0):
    """why a recording which holds enough can still pass our tape, which keeps 511 changes, or a round of most ms"""
    if (found.get("changes") or 0) > 511:
        return "good ones over 511 changes apart"
    if ((found.get("tape ms") if most else found.get("ms")) or 0) > (most or 100):
        return "good ones further apart than a round lasts"
    return "over 511 changes before a right round" if changes > 511 else ""


def runs(levels, bit, rate, most=60):
    """first levels of a wire, each with its length in microseconds"""
    wire = levels >> bit & 1
    at = numpy.flatnonzero(wire[1:] != wire[:-1]) + 1
    ends = [0, *at.tolist()][:most]
    return " ".join(f"{int(wire[a])}x{(b - a) / rate * 1e6:.3g}" for a, b in zip(ends, ends[1:]))
