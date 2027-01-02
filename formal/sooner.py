#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that faster rtl does what older rtl did, on each clock, for any input and from any state

usage sooner.py OLD NEW, two folders of rtl, where NEW may hold more registers, each with a rule in sooner.v
both sides take every other register by name. a proof also shows that each rule holds after reset, and holds
one clock later wherever it holds now. last it plants faults in NEW, and each of these has to break a proof
"""

import collections
import pathlib
import re
import shutil
import sys
import tempfile

import equal
import twin
from equal import stop
from rules import settle

# one change each, where it is, what it was and what it becomes
FAULTS = [
    ("core.v", "x_more <= d_fork | d_spawn;", "x_more <= d_fork;"),
    ("core.v", "x_n <= d_fork ? d_insn[4:0] : 5'd2;", "x_n <= d_insn[4:0];"),
    ("core.v", "{4'b1000, 5'd2}", "{4'b0000, 5'd2}"),
    ("core.v", "(roots[i*4+:4] == t_root) & ~x_at[i]", "(roots[i*4+:4] == t_root)"),
    ("core.v", "x_at[g] & alive[g]", "x_at[g]"),
    ("core.v", "{N{d_v & ~d_host}} & ~die &", "{N{d_v & ~d_host}} &"),
    ("core.v", "(alive[i] | fill[i]) &", "alive[i] &"),
    ("core.v", "x_a[15:8] == x_b[15:8]", "x_a[15:9] == x_b[15:9]"),
    ("thread.v", "sum_m[6] | (&sum_m[5:0] & sum_l[6])", "sum_m[6]"),
    ("thread.v", "(far & ~event_now) ? ago : more", "more"),
    ("thread.v", "re_p ? 8'd1 : step", "step"),
    ("thread.v", "more_l[8] ? more_h : ago[16:8]", "ago[16:8]"),
    ("tape.v", "((|(left[7:0] & by)) & (|(left[7:0] & below)))", "(|(left[7:0] & by))"),
    ("tape.v", "~fin ? by : ~more ? now1 :", "~fin ? by :"),
]


def pair(gold, fast):
    """registers of both sides by name, and rules for all others"""
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    found, taken = {}, set()
    for flop, at in fast.flops.items():
        homes = {home[name] for name in fast.names[at.q] if name in home}
        if len(homes) > 1 or homes & taken:
            stop(f"{flop} fits {sorted(homes)}")
        taken |= homes
        for name in homes:
            if gold.flops[name].first != at.first:
                stop(f"{name} leaves reset with another level")
            found[flop] = name, gold.flops[name]
    if alone := gold.flops.keys() - taken:
        stop(f"{len(alone)} registers only in older rtl, {equal.group(sorted(alone))}")
    more = settle(fast, gold, {flop: at for flop, (_, at) in found.items()})
    fast.flops = {found[flop][0]: at for flop, at in fast.flops.items()}
    return more


def prove(old, new, slots):
    gold, fast = equal.source(old), equal.source(new)
    more = pair(gold, fast)
    print(len(gold.flops), "registers in both,", len(more), "only in faster rtl,", equal.group(more))
    results, opens = twin.compare(gold, fast, slots)
    if not equal.known(gold, opens, slots):
        stop("no proof that every level is known")
    return results


def main(old, new):
    slots = int(re.search(r"SLOTS = (\d+)", pathlib.Path(new, "top.v").read_text())[1])
    results = prove(old, new, slots)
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
                prove(old, here, slots)
                missed[was] += 1
                print(f"MISSED {was}")
            except SystemExit as end:
                print(f"broken by a fault, {was}, {str(end)[:150]}")
    if missed:
        stop(f"{len(missed)} faults got past this proof")


if __name__ == "__main__":
    main(*sys.argv[1:])
