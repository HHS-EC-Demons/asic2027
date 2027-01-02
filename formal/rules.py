# SPDX-License-Identifier: Apache-2.0
"""registers that know something one clock sooner, each told by registers beside it, as sooner.v says

a proof against a source without them puts that logic in their place, and has to show two things more, that each
register has this level after a reset, and that it has it one clock later wherever it has it now

gates of a layout have them under names of their own, so there the source gets them too, as lend and follow do
"""

import json
import pathlib
import re
import subprocess
import tempfile

from equal import PLAIN, stop
from logic import Flop, Logic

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


def homes(net):
    """flip-flops by their names in our core"""
    home = {re.sub(r"^u_core\.", "", name): flop for flop, at in net.flops.items() for name in net.names[at.q]}
    return home | {f"{name}[0]": flop for name, flop in home.items()}


def begin(law, levels):
    """levels our rules give right after a reset"""
    start = Logic({"cells": {}, "netnames": {"a": {"bits": [2], "hide_name": 1}}, "ports": {}})
    start.outs = graft(start, law, levels)
    start.tie({})
    return start.run({}, 1)


def keep(net):
    """puts each rule in place of its register, returns nets which have to be high for it to hold one clock later as well"""
    law, home = rules(), homes(net)
    of = {home[name]: name for name in law.outs if name in home}
    if not of:
        return {}
    beside = {name: net.flops[home[name]] for name in law.ins.values()}
    first = begin(law, {name: str(at.first) for name, at in beside.items()})
    now = graft(net, law, {name: at.q for name, at in beside.items()})
    later = graft(net, law, {name: at.next for name, at in beside.items()})
    resets, needs = {at.reset for at in beside.values()}, {}
    for flop, name in of.items():
        at = net.flops[flop]
        if first[name] != at.first:
            stop(f"{name} leaves reset against its rule")
        net.free.pop(at.q, None)
        net.made[at.q] = [now[name]], 0b10
        needs[f"{name}.rule"] = net.add([at.next, later[name]], 0b1001)
        needs |= {f"{name}.reset.{reset}": net.add([at.reset, reset], 0b1001) for reset in resets - {at.reset}}
    print(len(of), "registers that know something sooner follow their rules")
    return needs


def lend(net, like):
    """gives a netlist without them registers of our rules, under names LIKE has for them, returns these names"""
    law, home = rules(), homes(like)
    beside = {name: net.flops[home[name]] for name in law.ins.values()}
    first = begin(law, {name: str(at.first) for name, at in beside.items()})
    later = graft(net, law, {name: at.next for name, at in beside.items()})
    resets, new = {at.reset for at in beside.values()}, []
    if len(resets) > 1:
        stop("registers our rules read have more than one reset")
    for name in law.outs:
        if flop := home.get(name):
            if first[name] != like.flops[flop].first:
                stop(f"{name} leaves reset against its rule")
            net.last += 1  # no logic reads this net
            net.flops[flop] = Flop(net.last, None, later[name], *resets, first[name])
            new.append(flop)
    return new


def follow(gold, *others):
    """a register of our rules has only the level its rule gives, and never any other, right after Logic.tie"""
    law, home = rules(), homes(gold)
    names = {f"{home[name]}.now": name for name in law.outs if name in home}
    for net in (gold, *others) if names else ():
        pins = {}
        for name in law.ins.values():
            net.last += 1
            pins[name] = net.last
            net.free[net.last] = f"{home[name]}.now", 0
        now = graft(net, law, pins)
        for q, (name, low) in list(net.free.items()):
            if name in names:
                del net.free[q]
                net.made[q] = [now[names[name]]], 0b01 if low else 0b10


def settle(more, less, found):
    """takes registers only MORE has out of it, and adds results on both sides that say each keeps its rule

    found has each register of MORE that LESS has as well, by name in MORE, as it is in LESS
    """
    alone = more.flops.keys() - found.keys()
    if not alone:
        return []
    law = rules()
    home = homes(more)
    of = {}
    for name in law.outs:
        if (flop := home.get(name)) in alone:
            of[flop] = name
    if lost := alone - of.keys():
        stop(f"{len(lost)} registers without a rule, {sorted(lost)[:6]}")
    beside = {name: home[name] for name in law.ins.values()}
    first = begin(law, {name: str(more.flops[flop].first) for name, flop in beside.items()})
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
