# SPDX-License-Identifier: Apache-2.0
"""registers that know something one clock sooner, each told by registers beside it, as sooner.v says

a proof against a source without them puts that logic in their place, and has to show two things more, that each
register has this level after a reset, and that it has it one clock later wherever it has it now
"""

import json
import pathlib
import re
import subprocess
import tempfile

from equal import PLAIN, stop
from logic import Logic

BOOK = pathlib.Path(__file__).parent / "sooner.v"


def rules():
    """logic of sooner.v, by names of its ports"""
    with tempfile.TemporaryDirectory() as here:
        subprocess.run(["yosys", "-q", "-p", f"read_verilog -sv {BOOK}; proc; opt; techmap; opt; write_json {here}/rules.json"], check=True)
        net = Logic(json.loads(pathlib.Path(here, "rules.json").read_text())["modules"]["sooner"])
    for cell in net.cells.values():
        ins, table = PLAIN[cell["type"]]
        net.made[cell["connections"]["Y"][0]] = [cell["connections"][p][0] for p in ins], table
    net.tie({})
    return net


def graft(net, law, levels):
    """puts logic of our rules into a netlist, with levels for its inputs, returns nets of its outputs"""
    spot = {"0": "0", "1": "1", "x": "x"} | {bit: levels[name] for bit, name in law.ins.items()}
    for made in law.order():
        pins, table = law.made[made]
        spot[made] = net.add([spot[p] for p in pins], table)
    return {name: spot[bit] for name, bit in law.outs.items()}


def settle(more, less, found):
    """takes registers only MORE has out of it, and adds results on both sides that say each keeps its rule

    found has each register of MORE that LESS has as well, by name in MORE, as it is in LESS
    """
    alone = more.flops.keys() - found.keys()
    if not alone:
        return []
    law = rules()
    home = {re.sub(r"^u_core\.", "", name): flop for flop, at in more.flops.items() for name in more.names[at.q]}
    home |= {f"{name}[0]": flop for name, flop in home.items()}
    of = {}
    for name in law.outs:
        if (flop := home.get(name)) in alone:
            of[flop] = name
    if lost := alone - of.keys():
        stop(f"{len(lost)} registers without a rule, {sorted(lost)[:6]}")
    beside = {name: home[name] for name in law.ins.values()}
    start = Logic({"cells": {}, "netnames": {"a": {"bits": [2], "hide_name": 1}}, "ports": {}})
    start.outs = graft(start, law, {name: str(more.flops[flop].first) for name, flop in beside.items()})
    start.tie({})
    first = start.run({}, 1)
    now = graft(more, law, {name: more.flops[flop].q for name, flop in beside.items()})
    later = graft(less, law, {name: found[flop].next for name, flop in beside.items()})
    reset = found[next(iter(beside.values()))].reset
    for flop, name in of.items():
        at = more.flops.pop(flop)
        if first[name] != at.first:
            stop(f"{name} leaves reset against its rule")
        more.made[at.q] = [now[name]], 0b10
        more.outs[f"{name}.later"], less.outs[f"{name}.later"] = at.next, later[name]
        more.outs[f"{name}.reset"], less.outs[f"{name}.reset"] = at.reset, reset
    return sorted(of.values())
