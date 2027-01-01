#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that faster rtl does what older rtl did, on each clock, for any input and from any state

usage sooner.py OLD NEW, two folders of rtl, where NEW may hold more registers, each with a rule in sooner.v
both sides take every other register by name. a proof also shows that each rule holds after reset, and holds
one clock later wherever it holds now. last it plants faults in NEW, and each of these has to break a proof
"""

import collections
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import equal
import twin
from equal import PLAIN, stop
from logic import Logic

RULES = pathlib.Path(__file__).parent / "sooner.v"
# one change each, where it is, what it was and what it becomes
FAULTS = [
    ("core.v", "x_more <= d_fork | d_spawn;", "x_more <= d_fork;"),
    ("core.v", "x_n <= d_fork ? d_insn[4:0] : 5'd2;", "x_n <= d_insn[4:0];"),
    ("core.v", "{4'b1000, 5'd2}", "{4'b0000, 5'd2}"),
    ("core.v", "(roots[i*4+:4] == t_root) & (x_tid != i[3:0])", "(roots[i*4+:4] == t_root)"),
    ("core.v", "x_go & alive[g] & (x_tid == g[3:0])", "x_go & (x_tid == g[3:0])"),
    ("thread.v", "sum_m[6] | (&sum_m[5:0] & sum_l[6])", "sum_m[6]"),
]


def rules():
    """logic of sooner.v, by names of its ports"""
    subprocess.run(["yosys", "-q", "-p", f"read_verilog -sv {RULES}; proc; opt; techmap; opt; write_json rules.json"], check=True)
    net = Logic(json.load(open("rules.json"))["modules"]["sooner"])
    for cell in net.cells.values():
        ins, table = PLAIN[cell["type"]]
        net.made[cell["connections"]["Y"][0]] = [cell["connections"][p][0] for p in ins], table
    return net


def graft(net, law, levels):
    """puts logic of our rules into a netlist, with levels for its inputs, returns nets of its outputs"""
    law.tie({})
    spot = {"0": "0", "1": "1", "x": "x"} | {bit: levels[name] for bit, name in law.ins.items()}
    for made in law.order():
        pins, table = law.made[made]
        spot[made] = net.add([spot[p] for p in pins], table)
    return {name: spot[bit] for name, bit in law.outs.items()}


def settle(gold, new, law):
    """takes registers only NEW has out of it, and adds results that say each keeps its rule"""
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    flops, more = {}, {}
    for flop, at in new.flops.items():
        homes = {home[name] for name in new.names[at.q] if name in home}
        if len(homes) > 1:
            stop(f"{flop} fits {sorted(homes)}")
        if homes:
            if (name := homes.pop()) in flops:
                stop(f"{name} has two registers")
            if gold.flops[name].first != at.first:
                stop(f"{name} leaves reset with another level")
            flops[name] = at
        else:
            names = {n.removeprefix("u_core.") for n in new.names[at.q]}
            names |= {f"{n}[0]" for n in names}
            if not (rule := names & law.outs.keys()):
                stop(f"{flop} has no rule")
            more[rule.pop()] = at
    if alone := gold.flops.keys() - flops.keys():
        stop(f"{len(alone)} registers only in older rtl, {equal.group(sorted(alone))}")
    spots = {name: flops[home[f"u_core.{name}"]] for name in law.ins.values()}
    start = Logic({"cells": {}, "netnames": {"a": {"bits": [2], "hide_name": 1}}, "ports": {}})
    start.outs = graft(start, law, {name: str(at.first) for name, at in spots.items()})
    start.tie({})
    levels = start.run({}, 1)
    now = graft(new, law, {name: at.q for name, at in spots.items()})
    later = graft(gold, law, {name: gold.flops[home[f"u_core.{name}"]].next for name in law.ins.values()})
    reset = gold.flops[home[f"u_core.{next(iter(law.ins.values()))}"]].reset
    for name, at in more.items():
        if levels[name] != at.first:
            stop(f"{name} leaves reset against its rule")
        new.made[at.q] = [now[name]], 0b10
        new.outs[f"{name} later"], gold.outs[f"{name} later"] = at.next, later[name]
        new.outs[f"{name} reset"], gold.outs[f"{name} reset"] = at.reset, reset
    new.flops = flops
    return sorted(more)


def prove(old, new, law, slots):
    gold, fast = equal.source(old), equal.source(new)
    more = settle(gold, fast, law)
    print(len(gold.flops), "registers in both,", len(more), "only in faster rtl,", equal.group(more))
    gold.outs = {name.replace(" ", "_"): net for name, net in gold.outs.items()}
    fast.outs = {name.replace(" ", "_"): net for name, net in fast.outs.items()}
    results, opens = twin.compare(gold, fast, slots)
    if not equal.known(gold, opens, slots):
        stop("no proof that every level is known")
    return results


def main(old, new):
    slots = int(re.search(r"SLOTS = (\d+)", pathlib.Path(new, "top.v").read_text())[1])
    law = rules()
    results = prove(old, new, law, slots)
    print(f"PROVED all {results} results equal, for any input and from any state, with {slots} slots")
    missed = collections.Counter()
    for file, was, now in FAULTS:
        text = pathlib.Path(new, file).read_text()
        if text.count(was) != 1:
            print(f"not here, {was}")
            continue
        with tempfile.TemporaryDirectory() as here:
            shutil.copytree(new, here, dirs_exist_ok=True)
            pathlib.Path(here, file).write_text(text.replace(was, now))
            try:
                prove(old, here, law, slots)
                missed[was] += 1
                print(f"MISSED {was}")
            except SystemExit as end:
                print(f"broken by a fault, {was}, {str(end)[:150]}")
    if missed:
        stop(f"{len(missed)} faults got past this proof")


if __name__ == "__main__":
    main(*sys.argv[1:])
