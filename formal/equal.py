#!/usr/bin/env python3
"""proves that gates of a finished layout compute what our source says, for any input and from any state

both leave reset in one state, so equal next states and equal outputs hold for any length of run

usage equal.py SOURCE GATES.v CELLS.lib
"""

import collections
import functools
import heapq
import json
import pathlib
import random
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "web/layout"))

import read  # noqa: E402
from logic import Flop, Logic, look  # noqa: E402

TOP = "tt_um_hhs_asic2027"
TRIES = 4096  # random states before a proof starts, so a wrong gate shows up with a name
EVERY = (1 << TRIES) - 1

# truth tables of simple yosys gates, first input is lowest bit
PLAIN = {"$_BUF_": ("A", 0b10), "$_NOT_": ("A", 0b01), "$_AND_": ("AB", 0b1000), "$_OR_": ("AB", 0b1110),
         "$_XOR_": ("AB", 0b0110), "$_NAND_": ("AB", 0b0111), "$_NOR_": ("AB", 0b0001), "$_XNOR_": ("AB", 0b1001),
         "$_ANDNOT_": ("AB", 0b0010), "$_ORNOT_": ("AB", 0b1011), "$_MUX_": ("ABS", 0b11001010)}
MUX = 0b11001010


def stop(text):
    raise SystemExit(f"FAIL {text}")


def yosys(name, script):
    subprocess.run(["yosys", "-q", "-p", f"{script}; write_json {name}.json"], check=True)
    return json.load(open(f"{name}.json"))["modules"][TOP]


def source(folder, loose=False):
    files = " ".join(sorted(str(p) for p in pathlib.Path(folder).glob("*.v")))
    net = Logic(yosys("source", f"read_verilog -sv {files}; hierarchy -check -top {TOP}; proc; flatten -noscopeinfo; "
                      "memory; opt_expr; opt_clean; techmap; opt_expr; opt_clean"))
    for name, cell in net.cells.items():
        kind, pins = cell["type"], cell["connections"]
        if kind in PLAIN:
            ins, table = PLAIN[kind]
            net.made[pins["Y"][0]] = [pins[p][0] for p in ins], table
        elif kind in ("$_DFF_PN0_", "$_DFF_PN1_"):
            if "clk" not in net.names[pins["C"][0]]:
                stop(f"{name} has another clock")
            q = pins["Q"][0]
            net.flops[(net.names[q] or [f"net{q}"])[0]] = Flop(q, None, pins["D"][0], pins["R"][0], int(kind[-2]))
        elif kind == "$_DFF_P_" and loose:      # no reset, so nobody knows its first level
            q = pins["Q"][0]
            net.flops[(net.names[q] or [f"net{q}"])[0]] = Flop(q, None, pins["D"][0], "1", None)
        elif kind.startswith("RM_IHPSG13"):
            net.memory(name, pins)
        else:
            stop(f"{name} is a {kind}")
    return net


def clock(net, gated, bit):
    """follows a clock back to its pin, returns nets which must be high for an edge to pass"""
    gates, turned = [], False
    while net.ins.get(bit) != "clk[0]":
        if bit in gated:
            if turned:
                stop("a clock is turned behind a clock gate")
            gate, bit = gated[bit]
            gates.append(gate)
        elif bit in net.made and len(net.made[bit][0]) == 1:
            (bit,), table = net.made[bit]
            turned ^= table == 0b01
        else:
            stop(f"clock {net.names[bit]} comes from logic")
    if turned:
        stop("a flip-flop runs on falling edges")
    return gates


def layout(path, lib):
    kinds, net = read.liberty(lib), Logic(yosys("gates", f"read_verilog {path}"))
    gated, kept = {}, []
    for name, cell in net.cells.items():
        kind, pins = cell["type"], cell["connections"]
        if kind.startswith("RM_IHPSG13"):
            net.memory(name, pins)
            kept.append((name, None, pins))
        elif kind not in kinds:
            stop(f"{name} is a {kind}")
        elif not kinds[kind]["keep"]:
            for pin, table in kinds[kind]["out"].items():
                if pins.get(pin):
                    net.made[pins[pin][0]] = [pins[p][0] for p in kinds[kind]["in"]], table
        elif "GCLK" in kinds[kind]["out"]:
            gated[pins["GCLK"][0]] = pins["GATE"][0], pins["CLK"][0]
        else:
            kept.append((name, kind, pins))
    for name, kind, pins in kept:
        if not kind:
            if clock(net, gated, pins["A_CLK"][0]):
                stop(f"{name} has a gated clock")
            continue
        q, qn = (pins[p][0] if pins.get(p) else None for p in ("Q", "Q_N"))
        after = pins["D"][0]
        for on in clock(net, gated, pins["CLK"][0]):
            after = net.add([q or net.add([qn], 0b01), after, on], MUX)
        net.flops[name] = Flop(q, qn, after, pins["RESET_B"][0], 0)
    return net, len(gated)


def named(gold, gate):
    """pairs flip-flops by names a layout kept on wires behind them"""
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    behind, found = collections.defaultdict(list), {}
    for out, (pins, table) in gate.made.items():
        if len(pins) == 1:
            behind[pins[0]].append((out, table == 0b01))
    for flop, at in gate.flops.items():
        spots = [(net, low) for net, low in ((at.q, 0), (at.qn, 1)) if net is not None]
        for net, low in spots:  # grows as it goes
            flops = [home[n] for n in gate.names[net] if n in home and gold.flops[home[n]].first == low]
            if flops:
                found[flop] = flops[0]
                break
            spots += [(out, low ^ turned) for out, turned in behind[net]]
    return found


def tie(gold, gate, found):
    """same names on both sides, a flip-flop always leaves reset low, so some hold their register turned"""
    gold.tie({f: (f, 0, f) for f in gold.flops})
    seen, shared = set(), {}
    for flop in gate.flops:
        home = found.get(flop, flop)
        shared[flop] = home, gold.flops[home].first if flop in found else 0, flop if home in seen else home
        if flop in found and home in seen:
            for end in "next", "reset":
                gold.want[f"{flop}.{end}"] = gold.want[f"{home}.{end}"]
        seen.add(home)
    gate.tie(shared)


def shared(gold, gate):
    return sorted({name for net in (gold, gate) for name, _ in net.free.values()})


def levels(roll):
    """random levels, in most tries one level is rare, so registers which seldom change show up too"""
    a, b, c, d, e = (roll.getrandbits(TRIES) for _ in range(5))
    quarter = TRIES // 4
    parts = [a, a & b & c, a | b | c, a & b & c & d & e]
    return sum((part >> quarter * k & (1 << quarter) - 1) << quarter * k for k, part in enumerate(parts))


def told(gold, gate, found):
    """pairs others by what each does next, with all of these at reset and everything else at random"""
    roll, trail, stuck = random.Random(1), collections.defaultdict(tuple), 0
    while True:
        left = sorted(gold.flops.keys() - set(found.values()))
        lost = sorted(gate.flops.keys() - found.keys())
        if not stuck:
            print(len(left), "registers and", len(lost), "flip-flops without a partner")
        if not left or not lost or stuck == 40:
            return left, lost
        tie(gold, gate, found)
        start = {f: EVERY * gold.flops[f].first for f in left} | dict.fromkeys(lost, 0)
        inputs = {name: levels(roll) for name in shared(gold, gate)} | {f"{f}.now": v for f, v in start.items()}
        sure = {gold.sure[net] for net, _ in gold.want.values() if net in gold.sure}
        a, b = gold.run(inputs, EVERY, *sure), gate.run(inputs, EVERY)
        known = EVERY
        for net in sure:
            known &= a[net] or EVERY
        for side, flops in (a, left), (b, lost):
            for f in flops:
                trail[f] += (side[f"{f}.next"] ^ start[f]) & known,
        alike = collections.defaultdict(lambda: ([], []))
        for k, flops in enumerate((left, lost)):
            for f in flops:
                alike[trail[f]][k].append(f)
        new = {there[0]: here[0] for here, there in alike.values() if len(here) == len(there) == 1}
        if not new and stuck > 6:  # flip-flops which do alike may share out their names in any way
            new = {f: g for here, there in alike.values() if len(here) == len(there) for g, f in zip(here, there)}
        stuck += 1
        if new:
            found |= new
            trail.clear()
            stuck = 0


def group(names):
    return ", ".join(f"{n} {name}" for name, n in collections.Counter(re.sub(r"\d+", "#", n) for n in names).most_common(12))


def write(path, inputs, parts, results):
    with open(path, "w") as f:
        print(f".model {TOP}", file=f)
        for name in inputs:
            print(".inputs", name, file=f)
        for name in results:
            print(".outputs", name, file=f)
        for mark, net in parts:
            net.write(f, mark)
        for name, spots in results.items():
            print(".names", *(n for n, _ in spots), name, file=f)
            print("".join(str(1 - low) for _, low in spots), "1", file=f)
        print(".end", file=f)


def same(inputs, found=None, **sides):
    """hands two netlists to abc, true once it has a proof that no input tells them apart, else found gets one that does"""
    for name, (parts, results) in sides.items():
        write(f"{name}.blif", inputs, parts, results)
    script = "; ".join(f"read_blif {name}.blif; strash; print_stats; write_aiger {name}.aig" for name in sides)
    files = " ".join(f"{name}.aig" for name in sides)
    out = subprocess.run(["yosys-abc", "-c", f"{script}; &cec -v {files}"], capture_output=True, text=True).stdout
    print(out)
    if at := re.search(r"zero-based number (\d+)", out):
        print("differs in", list(results)[int(at[1])])
        if found is not None and (bits := re.search(r"INPUT: a = \d+'h([0-9A-F]+)", out)):
            found |= {name: int(bits[1], 16) >> i & 1 for i, name in enumerate(inputs)}
    return "Networks are equivalent" in out


def noticed(gate, inputs, right, opens, count=1000):
    """turns one line in a table of one gate, many times, and counts how often a result differs from our source"""
    order = gate.order()
    level = gate.run(inputs, EVERY, *order, *gate.free) | {"0": 0, "1": EVERY, "x": 0}
    rank, fed, ends = {net: i for i, net in enumerate(order)}, collections.defaultdict(set), collections.defaultdict(list)
    for net in order:
        for p in gate.made[net][0]:
            fed[p].add(rank[net])
    for name, (net, _) in gate.want.items():
        ends[net].append(right.get(opens.get(name), EVERY))
    roll, how = random.Random(4), collections.Counter()
    for first in roll.choices([net for net in order if gate.made[net][0]], k=count):
        pins, table = gate.made[first]
        got = look([level[p] for p in pins], table ^ 1 << roll.randrange(1 << len(pins)), EVERY)
        new = {} if got == level[first] else {first: got}
        todo, done = list(fed[first] if new else []), set()
        heapq.heapify(todo)
        while todo:
            if (n := heapq.heappop(todo)) in done:
                continue
            done.add(n)
            pins, table = gate.made[order[n]]
            got = look([new.get(p, level[p]) for p in pins], table, EVERY)
            if got != level[order[n]]:
                new[order[n]] = got
                for m in fed[order[n]]:
                    heapq.heappush(todo, m)
        seen = any((got ^ level[net]) & sure for net, got in new.items() for sure in ends[net])
        how["seen" if seen else "quiet" if new else "never met"] += 1
    print(f"one wrong line in a table of one gate, {how['seen']} of {count} show on these states, {how['never met']} never meet their inputs, {how['quiet']} reach no result")


def equal(gold, gate):
    """where our source leaves a level open, both sides must only agree once it is known"""
    one, other, inputs = {}, {}, shared(gold, gate)
    for name, (net, low) in gold.want.items():
        also = [(f"s.{gold.sure[net]}", 0)] if net in gold.sure else []
        one[name] = [(f"s.{net}", low), *also]
        net, low = gate.want[name]
        other[name] = [(f"g.{net}", low), *also]
    gold.want |= {f"known {net}": (net, 0) for net in gold.sure.values()}
    return same(inputs, source=([("s.", gold)], one), gates=([("g.", gate), ("s.", gold)], other))


def known(gold, opens, slots):
    """slot numbers stay below their count from reset on, and while these do every level is known, unless a memory is off and drops it

    registers that know something sooner have to keep their rules as well, see rules.py
    """
    from rules import keep  # which reads this file
    ids, low = collections.defaultdict(dict), sum(1 << v for v in range(slots))
    for flop, at in gold.flops.items():
        for name in gold.names[at.q]:
            if found := re.fullmatch(r"(.*\b\w*tid|.*\.root)\[([0-3])\]", name):
                ids[found[1]][int(found[2])] = flop, at
    print("slot numbers in", ", ".join(sorted(ids)))
    if any(sum(bits[i][1].first << i for i in range(4)) >= slots for bits in ids.values()):
        return False
    now = [gold.add([bits[i][1].q for i in range(4)], low) for bits in ids.values()]
    needs = {f"{name}.next": gold.add([bits[i][1].next for i in range(4)], low) for name, bits in ids.items()}
    for name, net in opens.items():
        ram, _, pin = name.partition(".A_")
        needs[name] = gold.add([net, gold.want[f"{ram}.A_MEN[0]"][0]], 0b1011) if pin and not pin.startswith("MEN") else net
    needs |= keep(gold)
    roll = random.Random(3)  # a few tries first, so a level nobody set shows up with a name
    inputs = {name: levels(roll) for name in shared(gold, gold)}
    for bits in ids.values():
        numbers = [roll.randrange(slots) for _ in range(TRIES)]
        for i in range(4):
            inputs[f"{bits[i][0]}.now"] = sum((n >> i & 1) << k for k, n in enumerate(numbers))
    got = gold.run(inputs, EVERY, *now, *needs.values())
    fits = functools.reduce(lambda a, b: a & b, (got[net] for net in now), EVERY)
    if unset := [name for name, net in needs.items() if ~got[net] & fits]:
        stop(f"{len(unset)} results break a rule or read a level nobody set in {fits.bit_count()} random states, {group(unset)}")
    before = functools.reduce(lambda a, b: gold.add([a, b], 0b1000), now, "1")
    good = {name: gold.add([before, net], 0b1101) for name, net in needs.items()}
    gold.want |= {f"good {name}": (net, 0) for name, net in good.items()}
    return same(shared(gold, gold), always=([("s.", gold)], {name: [(f"s.{net}", 0)] for name, net in good.items()}), true=([], dict.fromkeys(good, [])))


def main(folder, path, lib):
    gold, (gate, gated) = source(folder), layout(path, lib)
    print(len(gold.flops), "registers in source,", len(gate.flops), "flip-flops,", gated, "clock gates and", len(gate.cells), "cells in layout")
    if twins := gold.merge():
        print(len(twins), "registers always agree with another one,", ", ".join(f"{b} with {a}" for a, b in twins[:12]))
    found = named(gold, gate)
    print(len(found), "flip-flops found by name")
    tie(gold, gate, found)
    gold.doubt()
    left, lost = told(gold, gate, found)
    tie(gold, gate, found)
    if lost:
        stop(f"no register for {group(lost)}, {[gate.names[gate.flops[f].q] for f in lost[:20]]}, left are {', '.join(left[:40])}")
    for f in left:  # a layout leaves out registers which never leave their first level, so both sides must agree on that
        q, first = gold.flops[f].q, gold.flops[f].first
        del gold.free[q], gold.want[f"{f}.reset"]
        gold.made[q] = [], first
        gate.want[f"{f}.next"] = str(first), 0
    print(len(left), "registers never leave their first level,", group(left))
    for side, one, other in ("source", gold, gate), ("layout", gate, gold):
        if alone := one.want.keys() - other.want.keys():
            stop(f"{len(alone)} results only in {side}, {group(alone)}")
    opens = {n: gold.sure[net] for n, (net, _) in gold.want.items() if net in gold.sure}
    print(len(opens), "results may read a level nobody set,", group(opens))
    roll = random.Random(2)
    inputs = {name: roll.getrandbits(TRIES) for name in shared(gold, gate)}
    a, b = gold.run(inputs, EVERY, *set(opens.values())), gate.run(inputs, EVERY)
    wrong = {n: ((a[n] ^ b[n]) & a.get(opens.get(n), EVERY)).bit_count() for n in gold.want}
    wrong = {n: count for n, count in wrong.items() if count}
    print(len(gold.want), "results on", TRIES, "random states,", len(wrong), "differ")
    if wrong:
        stop(f"{group(wrong)}, most often {max(wrong, key=wrong.get)}")
    noticed(gate, inputs, a, opens)
    results = len(gold.want)
    if not equal(gold, gate):
        stop("no proof")
    print(f"PROVED all {results} results equal, for any input and from any state")
    if opens:
        slots = int(re.search(r"SLOTS = (\d+)", pathlib.Path(folder, "top.v").read_text())[1])
        if not known(gold, opens, slots):
            stop("no proof that every level is known")
        print(f"PROVED no result ever reads a level nobody set, with {slots} slots")


if __name__ == "__main__":
    main(*sys.argv[1:])
