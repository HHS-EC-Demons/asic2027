#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that a chip whose slots rest without a thread does what an older chip did, on each clock and for any input

usage rest.py OLD NEW, two folders of rtl

a few registers of a resting slot hold an old level, so both chips may differ there and nowhere else
  ckd, ind and swap        count only while a port runs
  seen, dd, cd, w, woke, str    count only with a thread, or while a copy of it is on its way
it starts from any state where these rules hold and a port runs only with a thread, and shows that every
output is equal and that rules hold one clock later, and both chips leave reset in one state
"""

import random
import re
import sys

from equal import EVERY, MUX, levels, same, shared, source, stop

RUNS = r"(u_core\.slot\[\d+\]\.t)\.(ckd|ind|swap)(\[\d+\])?"
LIVES = r"(u_core\.slot\[\d+\]\.t)\.(seen|dd|cd|w|woke|str)(\[\d+\])?"
AND, OR, NOT, IF = 0b1000, 0b1110, 0b01, 0b1101


def main(old, new):
    gold, twin = source(old), source(new)
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    pair, rule = {}, {}
    for flop, at in twin.flops.items():
        found = {home[name] for name in twin.names[at.q] if name in home}
        if len(found) != 1:
            stop(f"{flop} has {len(found)} partners, {twin.names[at.q][:5]}")
        pair[flop] = found.pop()
        if at.first != gold.flops[pair[flop]].first:
            stop(f"{flop} leaves reset at another level")
        for name in twin.names[at.q]:
            for kind in RUNS, LIVES:
                if at_name := re.fullmatch(kind, name):
                    rule[flop] = at_name[1], kind
    if len(set(pair.values())) != len(pair):
        stop("two registers share a partner")
    left = gold.flops.keys() - set(pair.values())
    print(len(gold.flops), "and", len(twin.flops), "registers,", len(rule), "may differ in a resting slot,", len(left), "never move,", ", ".join(sorted(left)))
    slots = sorted({slot for slot, _ in rule.values()})
    gold.tie({f: (f, 0, f) for f in gold.flops})
    twin.tie({f: (pair[f], 0, pair[f]) for f in twin.flops})

    def spot(net, name):
        """a register by its name, as it is now and as it will be"""
        for flop, at in net.flops.items():
            if name in net.names[at.q]:
                return at
        stop(f"no register {name}")

    def cares(net, slot, kind, when):
        """whether both chips have to agree on such a register"""
        if kind == RUNS:
            return getattr(spot(net, f"{slot}.run"), when)
        number = int(re.search(r"\d+", slot)[0])
        bits = [getattr(spot(net, f"u_core.from_tid[{i}]"), when) for i in range(4)]
        sent = net.add([net.add(bits, 1 << number), getattr(spot(net, "u_core.busy"), when)], AND)
        return net.add([net.add([getattr(spot(net, f"{slot}.{w}"), when) for w in ("alive", "fill")], OR), sent], OR)

    now = {key: cares(twin, *key, "q") for key in set(rule.values())}
    later = {key: cares(gold, *key, "next") for key in set(rule.values())}
    for flop, key in rule.items():
        q = twin.flops[flop].q
        here, other = twin.add([], 0), twin.add([], 0)
        del twin.made[here], twin.made[other], twin.free[q]
        twin.free[here], twin.free[other] = (f"{pair[flop]}.now", 0), (f"{pair[flop]}.old", 0)
        twin.made[q] = [other, here, now[key]], MUX
    for flop in left:
        q, first = gold.flops[flop].q, gold.flops[flop].first
        del gold.free[q], gold.want[f"{flop}.reset"]
        gold.made[q] = [], first
        twin.want[f"{flop}.next"] = str(first), 0
    for net in gold, twin:          # a port runs only with a thread
        for slot in slots:
            run, alive = spot(net, f"{slot}.run").q, spot(net, f"{slot}.alive").q
            free = net.add([], 0)
            del net.made[free]
            net.free[free] = net.free.pop(run)
            net.made[run] = [free, alive], AND
    for slot in slots:
        gold.want[f"{slot} runs alive"] = gold.add([spot(gold, f"{slot}.run").next, spot(gold, f"{slot}.alive").next], IF), 0
        twin.want[f"{slot} runs alive"] = "1", 0
    if alone := gold.want.keys() ^ twin.want.keys():
        stop(f"{len(alone)} results on one side, {sorted(alone)[:9]}")
    gold.doubt()
    twin.doubt()
    counts = {f"{pair[flop]}.next": later[key] for flop, key in rule.items()}

    roll, wrong = random.Random(1), {}
    for _ in range(8):
        inputs = {name: levels(roll) for name in shared(gold, twin)}
        a = gold.run(inputs, EVERY, *set(gold.sure.values()), *set(counts.values()))
        b = twin.run(inputs, EVERY, *set(twin.sure.values()))
        for name, (net, _) in gold.want.items():
            far = twin.want[name][0]
            sure = a[gold.sure[net]] if net in gold.sure else EVERY
            clear = b[twin.sure[far]] if far in twin.sure else EVERY
            if differs := (a[name] ^ b[name] | ~clear) & sure & (a[counts[name]] if name in counts else EVERY):
                wrong[name] = wrong.get(name, 0) + differs.bit_count()
    print(len(gold.want), "results,", len(wrong), "differ in random states")
    if wrong:
        stop(", ".join(f"{name} {n}" for name, n in sorted(wrong.items(), key=lambda w: -w[1])[:20]))

    one, other, kept = {}, {}, dict(gold.want)
    for name, (net, low) in kept.items():
        far, turned = twin.want[name]
        also = [(f"s.{gold.sure[net]}", 0)] if net in gold.sure else []
        also += [(f"s.{counts[name]}", 0)] if name in counts else []
        one[name], other[name] = [(f"s.{net}", low), *also], [(f"g.{far}", turned), *also]
        if far in twin.sure:
            one[f"sure.{name}"], other[f"sure.{name}"] = also or [("s.1", 0)], [(f"g.{twin.sure[far]}", 0), *also]
    for side in gold, twin:
        side.want = side.want | {f"known {net}": (net, 0) for net in side.sure.values()}
    gold.want |= {f"counts {net}": (net, 0) for net in counts.values()}
    if not same(shared(gold, twin), source=([("s.", gold)], one), twin=([("g.", twin), ("s.", gold)], other)):
        stop("no proof")
    print(f"PROVED all {len(kept)} results equal on each clock, for any input")


if __name__ == "__main__":
    main(*sys.argv[1:])
