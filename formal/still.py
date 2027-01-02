#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that no register moves on a clock its gate would stop, for any input and from any state

librelane_plugin_nest.py puts one clock gate in front of registers which rest together, and resting.py knows these by name.
Here each of them has to keep its level whenever that gate's signal is low.

usage still.py RTL [all], with all if our source itself holds each register of a slot without a thread
"""

import collections
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from equal import EVERY, MUX, levels, same, shared, source, stop  # noqa: E402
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
    unset = net.add([], 0)  # a level nobody set may be any
    del net.made[unset]
    net.free[unset] = "unset", 0
    for out, (pins, table) in net.made.items():
        net.made[out] = [unset if pin == "x" else pin for pin in pins], table
    needs = {}
    for home, flops in sorted(homes.items()):
        if home not in wires:
            stop(f"no signal {home}")
        for flop in flops:
            moves = net.add([net.flops[flop].q, net.flops[flop].next], 0b0110)
            needs[flop] = net.add([moves, wires[home]], 0b1101)
    print(len(net.flops), "registers,", len(net.flops) - len(lone), "behind", len(homes), "signals,", len(lone), "always have a clock")
    roll = random.Random(1)
    inputs = {name: levels(roll) for name in shared(net, net)}
    got = net.run(inputs, EVERY, *needs.values())
    if wrong := [flop for flop, out in needs.items() if got[out] != EVERY]:
        stop(f"{len(wrong)} registers move on a clock their gate would stop, {', '.join(wrong[:12])}")
    net.want |= {flop: (out, 0) for flop, out in needs.items()}
    if not same(shared(net, net), moves=([("s.", net)], {f: [(f"s.{out}", 0)] for f, out in needs.items()}), always=([], dict.fromkeys(needs, []))):
        stop("no proof")
    print(f"PROVED that none of {len(needs)} registers moves on a clock its gate would stop, for any input and from any state")


if __name__ == "__main__":
    main(sys.argv[1], "all" in sys.argv[2:])
