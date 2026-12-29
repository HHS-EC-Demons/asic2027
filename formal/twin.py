#!/usr/bin/env python3
"""proves that our chip in Hardcaml computes what our Verilog says, for any input and from any state

registers of both sides share a name after a few rules, so equal next levels and equal outputs hold for any length of run

usage twin.py SOURCE TWIN.v [MODULE]
"""

import pathlib
import random
import re
import shutil
import sys
import tempfile

import equal
from equal import EVERY, TRIES, group, stop

RULES = [  # what a name of our Hardcaml is called in our Verilog
    (r"\$binary_variant", ""),
]


def ours(name):
    for old, new in RULES:
        name = re.sub(old, new, name)
    return name


def read(*files):
    with tempfile.TemporaryDirectory() as folder:
        for file in files:
            shutil.copy(file, folder)
        return equal.source(folder)


def rename(net):
    net.names = {bit: [ours(name) for name in names] for bit, names in net.names.items()}
    net.ins = {bit: ours(name) for bit, name in net.ins.items()}
    net.outs = {ours(name): bit for name, bit in net.outs.items()}


def pair(gold, twin):
    """calls each register of our Hardcaml as in our Verilog, both have to leave reset with one level"""
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    found = {}
    for flop, at in twin.flops.items():
        homes = {home[name] for name in twin.names[at.q] if name in home}
        if len(homes) != 1:
            stop(f"{twin.names[at.q][:6]} fits {sorted(homes) or 'no register'}")
        if (flop := homes.pop()) in found:
            stop(f"{flop} has two registers")
        if gold.flops[flop].first != at.first:
            stop(f"{flop} leaves reset with another level")
        found[flop] = at
    if alone := gold.flops.keys() - found.keys():
        stop(f"{len(alone)} registers only in our Verilog, {group(sorted(alone))}")
    twin.flops = found


def compare(gold, twin):
    equal.tie(gold, twin, {})
    gold.doubt()
    for side, one, other in ("Verilog", gold, twin), ("Hardcaml", twin, gold):
        if alone := one.want.keys() - other.want.keys():
            stop(f"{len(alone)} results only in our {side}, {group(sorted(alone))}")
    opens = {name: gold.sure[net] for name, (net, _) in gold.want.items() if net in gold.sure}
    roll = random.Random(2)
    inputs = {name: equal.levels(roll) for name in equal.shared(gold, twin)}
    a, b = gold.run(inputs, EVERY, *set(opens.values())), twin.run(inputs, EVERY)
    wrong = [name for name in gold.want if (a[name] ^ b[name]) & a.get(opens.get(name), EVERY)]
    print(len(gold.want), "results on", TRIES, "random states,", len(wrong), "differ")
    if wrong:
        stop(group(wrong))
    results = len(gold.want)
    if not equal.equal(gold, twin):
        stop("no proof")
    print(f"PROVED all {results} results equal, for any input and from any state")


def main(folder, path, top=equal.TOP):
    equal.TOP = top
    gold, twin = read(*pathlib.Path(folder).glob("*.v")), read(path, pathlib.Path(folder, "sram_bb.v"))
    rename(twin)
    print(top, "has", len(gold.flops), "registers in our Verilog and", len(twin.flops), "in our Hardcaml")
    pair(gold, twin)
    compare(gold, twin)


if __name__ == "__main__":
    main(*sys.argv[1:])
