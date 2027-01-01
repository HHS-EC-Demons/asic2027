#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants a fault in our compiler, one at a time, and our bench has to notice each

every fault goes into a part which only tight programs use, and protocols of again.txt whose programs change are played
ends with an error if all plays of a faulty compiler go well
"""

import os
import sys
import types
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import draw                         # noqa: E402
import run                          # noqa: E402

FAULTS = [
    ("a sample stands behind a level change", "lines", "return speed, (soon + 1 + last - after) // 2", "return speed, last + 2"),
    ("a character has one delay", "lines", 'self.at["pq"[i % 2]]) for i, k', 'self.at["p"]) for i, k', '[(k, "pq"[i % 2]', '[(k, "p"'),
    ("a check has no bits to compare", "lines", 'if "ismatch" in self.each:', "if False:"),
    ("a check is not compared", "lines", 'each.replace("get", "get ismatch")', "each"),
    ("parts of a word change places", "lines", "shift = done if self.s.low_first else n - done - k", "shift = n - done - k if self.s.low_first else done"),
    ("long levels have a wrong delay", "lines", '"pq"[clocks > self.t]', '"pq"[clocks < self.t]'),
    ("samples of long levels do not move", "lines", 'b.set("p", clocks)\n            b.hear(', 'b.set("p", floor(self.t))\n            b.hear('),
    ("a tape starts at an old place", "lines", 'self.b.op("mark uio0")\n            self.b.line("do 1 { q: dz }")', 'self.b.line("do 1 { q: dz }")'),
    ("a last bit ends too soon", "lines", "self.hold = max(2, round(0.92 * self.T) - 3)", "self.hold = self.T // 4"),
    ("a stream sends a first word twice", "describe", 'for word in words[1:] + [f"jmp {on}"]:', "for word in words[1:]:"),
    ("a stream ends before its check", "describe", 'for g in more:', "for g in more[1:]:"),
    ("a device leaves its tape an edge late", "describe", "chunks(a - early)", "chunks(a)"),
    ("a device lands an edge late", "describe", "chunks(max(a - 1, 0)):\n                m.drive", "chunks(a):\n                m.drive"),
    ("a last bit of a request is taken wrong", "describe", "is{level} ;", "is{1 - level} ;"),
    ("a first bit of an answer is wrong", "describe", 'last(f"d{level}")', 'last(f"d{1 - level}")'),
    ("a first bit of an answer goes out twice", "describe", 'm.op("shr y, p, 1",', 'm.op("mov y, p",'),
]


def compiler(file, *changes):
    """our compiler with a fault"""
    made, names = {}, ("lines", "describe")
    for name in names:
        with open(os.path.join(HERE, "..", "tools", name + ".py")) as f:
            text = f.read()
        for old, new in zip(changes[::2], changes[1::2]) if name == file else ():
            assert text.count(old) == 1, f"{old} stands {text.count(old)} times in {name}.py"
            text = text.replace(old, new)
        made[name] = types.ModuleType(name)
        keep, sys.modules[name] = sys.modules.get(name), made[name]
        made[name + " before"] = keep
        exec(compile(text, name + ".py", "exec"), made[name].__dict__)
    for name in names:
        sys.modules[name] = made[name + " before"]
    return made["describe"]


def program(describe, text, role):
    try:
        return describe.write(text, role)[0]
    except describe.Limit:
        return None


def main():
    with open(os.path.join(HERE, "again.txt")) as f:
        texts = [draw.text(draw.draw(seed, int(i))) for seed, i in (line.split() for line in f if line.startswith("hard "))]
    right = [[program(run.describe, text, role) for role in run.ROLES] for text in texts]
    bad = False
    for what, file, *changes in FAULTS:
        run.describe = compiler(file, *changes)
        run.Limit = run.describe.Limit
        todo = [text for text, want in zip(texts, right)
                if any(got and got != old for got, old in zip((program(run.describe, text, role) for role in run.ROLES), want))]
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            wrong = sum(run.verdict(r) == "wrong" for r in pool.map(lambda text: run.bench(0, text, {}), todo))
        print(f"{what}, {wrong} of {len(todo)} programs go wrong", flush=True)
        bad |= not wrong
    sys.exit(bad)


if __name__ == "__main__":
    main()
