#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that no register moves on a clock its gate would stop, for any input and from any state

librelane_plugin_nest.py puts one clock gate in front of registers which rest together, and resting.py knows these by name.
Here each of them has to keep its level whenever that gate's signal is low, from any state where numbers of slots stay
below their count, which rest.py and equal.py both prove to last from reset on.

usage still.py RTL [all], with all if our source itself holds each register of a slot without a thread
"""

import collections
import pathlib
import re
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from equal import EVERY, levels, same, shared, source, stop  # noqa: E402
from rest import Rules  # noqa: E402
from resting import group  # noqa: E402


def main(folder, restless=False):
    net = source(folder)
    wires = {name: bit for bit, names in net.names.items() for name in names}
    homes, lone = collections.defaultdict(list), []
    for flop, at in net.flops.items():
        found = {group(name, restless) for name in net.names[at.q]} - {None}
        if len(found) > 1:
            stop(f"{flop} has two signals, {found}")
        homes[found.pop()].append(flop) if found else lone.append(flop)
    net.tie({f: (f, 0, f) for f in net.flops})
    slots = int(re.search(r"SLOTS = (\d+)", pathlib.Path(folder, "top.v").read_text())[1])
    facts = Rules(net, "q")
    fits = facts.every(*(facts.among(facts.number(name, 4), range(slots)) for name in facts.ids()))
    if gone := homes.keys() - wires.keys():
        stop(f"no signal {gone}")
    net.want |= {home: (wires[home], 0) for home in homes}
    net.doubt()
    needs = {}
    for home, flops in homes.items():
        on = net.add([wires[home], net.sure.get(wires[home], "1")], 0b1000)
        off = net.add([wires[home], net.sure.get(wires[home], "1")], 0b0100)
        for flop in flops:
            at = net.flops[flop]
            same_level = net.add([at.q, at.next, net.sure.get(at.next, "1")], 0b10010000)
            needs[flop] = net.add([on, off, same_level, fits], 0b1110101011111111)
    print(len(net.flops), "registers,", len(net.flops) - len(lone), "behind", len(homes), "signals,", len(lone), "always have a clock")
    roll = random.Random(1)
    inputs = {name: levels(roll) for name in shared(net, net)}
    homes_of = {name: flop for flop, at in net.flops.items() for name in net.names[at.q]}
    for name in facts.ids():        # most random states would break this rule
        numbers = [roll.randrange(slots) for _ in range(EVERY.bit_length())]
        for i in range(4):
            inputs[f"{homes_of[f'{name}[{i}]']}.now"] = sum((n >> i & 1) << k for k, n in enumerate(numbers))
    got = net.run(inputs, EVERY, *needs.values())
    if wrong := [flop for flop, out in needs.items() if got[out] != EVERY]:
        stop(f"{len(wrong)} registers move on a clock their gate would stop, {', '.join(wrong[:12])}")
    net.want |= {flop: (out, 0) for flop, out in needs.items()}
    if not same(shared(net, net), moves=([("s.", net)], {f: [(f"s.{out}", 0)] for f, out in needs.items()}), always=([], dict.fromkeys(needs, []))):
        stop("no proof")
    print(f"PROVED that none of {len(needs)} registers moves on a clock its gate would stop, for any input")


if __name__ == "__main__":
    main(sys.argv[1], "all" in sys.argv[2:])
