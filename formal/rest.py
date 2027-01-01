#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that a chip whose slots rest without a thread does what an older chip did, on each clock and for any input

usage rest.py OLD NEW, two folders of rtl

a few registers of a resting slot hold an old level, so both chips may differ there and nowhere else
  ckd, ind and swap        count only while a port runs
  seen, dd, cd, w, woke, str    count only with a thread, or while a copy of it is on its way
it starts from any state which keeps these rules and a few more below, and shows that every output is
equal and that all rules hold one clock later, and both chips leave reset in one state
  a port runs only with a thread, slot numbers stay below their count, and a copy goes in order
"""

import random
import re
import sys

from equal import EVERY, MUX, levels, same, shared, source, stop

RUNS = r"(u_core\.slot\[\d+\]\.t)\.(ckd|ind|swap)(\[\d+\])?"
LIVES = r"(u_core\.slot\[\d+\]\.t)\.(seen|dd|cd|w|woke|str)(\[\d+\])?"
AND, OR, NOT, IF = 0b1000, 0b1110, 0b01, 0b1101


class Rules:
    """facts about registers of a chip, as these are now or will be"""

    def __init__(self, net, when):
        self.net, self.when = net, when
        self.at = {name: flop for flop in net.flops.values() for name in net.names[flop.q]}

    def bit(self, name):
        if name not in self.at:
            stop(f"no register {name}")
        return getattr(self.at[name], self.when)

    def number(self, name, size, low=0):
        return [self.bit(f"{name}[{i}]") for i in range(low, low + size)]

    def among(self, bits, values):
        return self.net.add(bits, sum(1 << v for v in values))

    def every(self, *nets):
        out = nets[0]
        for n in nets[1:]:
            out = self.net.add([out, n], AND)
        return out

    def some(self, *nets):
        out = nets[0]
        for n in nets[1:]:
            out = self.net.add([out, n], OR)
        return out

    def no(self, *nets):
        return self.net.add([self.some(*nets)], NOT)

    def so(self, one, other):
        return self.net.add([one, other], IF)

    def cares(self, slot, kind):
        """whether both chips have to agree on such a register"""
        if kind == RUNS:
            return self.bit(f"{slot}.run")
        number = int(re.search(r"\d+", slot)[0])
        sent = self.every(self.bit("u_core.busy"), self.among(self.number("u_core.from_tid", 4), [number]))
        return self.some(self.bit(f"{slot}.alive"), self.bit(f"{slot}.fill"), sent)

    def ids(self):
        """registers which hold a number of a slot"""
        return sorted({n[:-3] for n in self.at if re.fullmatch(r".*(\b\w*tid|\.root)\[3\]", n)})

    def all(self, slots):
        bit, number, so, every, among = self.bit, self.number, self.so, self.every, self.among
        busy, d, x, m = (bit(f"u_core.{n}") for n in ("busy", "d_copy", "x_copy", "m_copy"))
        sending = self.some(*number("u_core.cp", 3))
        out = {f"{slot} runs alive": so(bit(f"{slot}.run"), bit(f"{slot}.alive")) for slot in slots}
        for name in self.ids():
            out[f"{name} below {len(slots)}"] = among(number(name, 4), range(len(slots)))
        out["sent while busy"] = so(self.some(sending, d, x, m), busy)
        for i in range(4):
            out[f"read from parent {i}"] = so(d, among([bit(f"u_core.d_tid[{i}]"), bit(f"u_core.from_tid[{i}]")], [0, 3]))
        out["read for host"] = so(d, every(bit("u_core.d_v"), bit("u_core.d_host")))
        out["sent as sum"] = so(x, every(bit("u_core.x_v"), among(number("u_core.x_insn", 2, 30), [1])))
        out["last pair read"] = so(every(d, among(number("u_core.d_hreg", 3), [7])), self.no(sending))
        out["last pair sent"] = so(every(x, among(number("u_core.x_insn", 4, 21), [9])), self.no(sending, d))
        out["last pair here"] = so(every(m, among(number("u_core.m_dst", 4), [9])), self.no(sending, d, x))
        return {name.replace(" ", "_"): net for name, net in out.items()}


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

    now, later = {}, {}
    for key in set(rule.values()):
        now[key] = Rules(twin, "q").cares(*key)
        later[key] = Rules(gold, "next").cares(*key)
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
    facts = Rules(gold, "q")
    given = facts.every(*facts.all(slots).values())
    for name, net in Rules(gold, "next").all(slots).items():
        gold.want[name], twin.want[name] = (net, 0), ("1", 0)
    print(len(slots), "slots, rules are", ", ".join(facts.all(slots)))
    if alone := gold.want.keys() ^ twin.want.keys():
        stop(f"{len(alone)} results on one side, {sorted(alone)[:9]}")
    gold.doubt()
    twin.doubt()
    counts = {f"{pair[flop]}.next": later[key] for flop, key in rule.items()}
    asked = [given, *set(counts.values())]

    roll, wrong = random.Random(1), {}
    for _ in range(8):
        inputs = {name: levels(roll) for name in shared(gold, twin)}
        for name in facts.ids():        # most random states would break a rule
            numbers = [roll.randrange(len(slots)) for _ in range(EVERY.bit_length())]
            for i in range(4):
                inputs[f"{home[f'{name}[{i}]']}.now"] = sum((n >> i & 1) << k for k, n in enumerate(numbers))
        for slot in slots:
            inputs[f"{home[f'{slot}.run']}.now"] &= inputs[f"{home[f'{slot}.alive']}.now"]
        a = gold.run(inputs, EVERY, *set(gold.sure.values()), *asked)
        b = twin.run(inputs, EVERY, *set(twin.sure.values()))
        for name, (net, _) in gold.want.items():
            far = twin.want[name][0]
            sure = a[gold.sure[net]] if net in gold.sure else EVERY
            clear = b[twin.sure[far]] if far in twin.sure else EVERY
            if differs := (a[name] ^ b[name] | ~clear) & sure & a[given] & (a[counts[name]] if name in counts else EVERY):
                wrong[name] = wrong.get(name, 0) + differs.bit_count()
    print(len(gold.want), "results,", len(wrong), "differ in random states,", a[given].bit_count(), "of", EVERY.bit_count(), "keep all rules in a last try")
    if wrong:
        stop(", ".join(f"{name} {n}" for name, n in sorted(wrong.items(), key=lambda w: -w[1])[:20]))

    one, other, kept = {}, {}, dict(gold.want)
    for name, (net, low) in kept.items():
        far, turned = twin.want[name]
        also = [(f"s.{given}", 0)] + ([(f"s.{gold.sure[net]}", 0)] if net in gold.sure else [])
        also += [(f"s.{counts[name]}", 0)] if name in counts else []
        one[name], other[name] = [(f"s.{net}", low), *also], [(f"g.{far}", turned), *also]
        if far in twin.sure:
            one[f"sure.{name}"], other[f"sure.{name}"] = also, [(f"g.{twin.sure[far]}", 0), *also]
    for side in gold, twin:
        side.want = side.want | {f"known {net}": (net, 0) for net in side.sure.values()}
    gold.want |= {f"counts {net}": (net, 0) for net in asked}
    if not same(shared(gold, twin), how="cec", source=([("s.", gold)], one), twin=([("g.", twin), ("s.", gold)], other)):
        stop("no proof")
    print(f"PROVED all {len(kept)} results equal on each clock, for any input")


if __name__ == "__main__":
    main(*sys.argv[1:])
