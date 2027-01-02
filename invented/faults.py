#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants a fault in our compiler, one at a time, and our bench has to notice each

protocols of again.txt whose programs change with a fault are played, a few times each with level changes as far off as allowed
ends with an error if all plays of a faulty compiler go well, or if one without a fault goes wrong
"""

import os
import sys
import types
from concurrent.futures import ThreadPoolExecutor

PLAYS = 8
MORE = 40                           # a host has to hit one instruction out of many, and a level change one clock
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
import draw                         # noqa: E402
import run                          # noqa: E402

RARE = [                            # few plays show these, beside a rival host which takes turns at memory where our program has least time
    ("none beside a rival host", ""),
    ("a host takes no turn of ours", "describe", 'now["turns"] += 1', "pass"),
    ("a host takes one turn of ours and no second one", "describe", 'now["free"] = now["ops"] + ceil((TURN - 1) / 3)', 'now["free"] = 1e9'),
    ("a clock of another chip waits for a host", "lines", "self.spare = 0          # an edge", "self.spare = 9          # an edge"),
    ("a level may begin as late as a host makes it", "lines", "self.spare = min(self.spare, most - off)", "pass"),
    ("a second thread takes no time of ours", "describe", "waits = 2 + 3 * ops // TURN", "pass"),
    ("a second thread is never held up", "describe", "return clocks + (clocks + TURN) // (TURN - 1)", "return 3 * ops"),
    ("a thread for our clock takes no time of ours", "describe", "waits += 1 + 3 * (ops + waits + 3) // m.code.T", "pass"),
    ("a sample stands too near a next level change", "lines", "return min(at, last - AFTER[self.speed()])", "return at"),
]
FAULTS = [
    ("none", ""),
    ("a slow edge is a missing one", "lines", "self.q = round(1.25 * t) - self.p", "self.q = round(t / 2)"),
    ("an answer comes as late as it may", "describe", "min(aim, b + 0.25 - loose)", "aim"),
    ("a tape plays before anyone listens", "describe", "play[::-1] if c.marked else play", "play"),
    ("a first half of a bit is heard late", "lines", "- AFTER[self.pace]), first + last", "), first + last"),
    ("a frame without words keeps a mark of its lead", "describe", "self.code.marks()", "pass"),
    ("an answer uses what has not come yet", "describe", "or self.tight and f.value is not None and not f.times", "or self.tight and not f.times"),
    ("changes of a waiting clock take no time", "describe", "(2 * k + 1) / (k * c.t)", "1e-9"),
    ("a stream may miss a first edge of its clock", "lines", "return self.soonest(2) if due == 0 else due", "return None"),
    ("a word of pulses comes from an old place", "describe", "{int(at) - 1}]", "{int(at)}]"),
    ("a jump between pulses takes no time", "lines", "ways[0][1] - 3", "ways[0][1]"),
    ("each pulse has one space", "lines", 'b.op(f"mov p, {space}")', 'b.op(f"mov p, {s0}")'),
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


def goes(sheet, plays, env):
    """a first thing that goes wrong in a few plays"""
    i, text = sheet
    each = (run.bench(k, text, {}, **env) for k in [i, *range(plays)])
    return next((f"{i} {role} {r[role]}" for r in each for role in run.ROLES if r.get(role)), "")


def main():
    with open(os.path.join(HERE, "again.txt")) as f:
        rows = [line.split() for line in f if not line.startswith("#")]
    drawn = [(int(row[1]), draw.draw(row[0], int(row[1]))) for row in rows if len(row) == 2]
    sheets = [(i, draw.text(p)) for i, p in drawn if p["rate"] >= 400000]       # slow ones take long and need no tight program
    right = [[program(run.describe, text, role) for role in run.ROLES] for _, text in sheets]
    bad = False
    for plays, env, (what, file, *changes) in [(PLAYS, {"WORST": "1"}, x) for x in FAULTS] + [(MORE, run.HARD, x) for x in RARE]:
        run.describe = compiler(file, *changes)
        run.Limit = run.describe.Limit
        todo = [sheet for sheet, want in zip(sheets, right) if not file or
                any(got and got != old for got, old in zip((program(run.describe, sheet[1], role) for role in run.ROLES), want))]
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            wrong = [why for why in pool.map(lambda x: goes(x, plays, env), todo) if why]
        print(f"fault {what}, {len(wrong)} of {len(todo)} protocols go wrong", flush=True)
        if not file or "-v" in sys.argv:
            print("\n".join(wrong))
        bad |= bool(wrong) != bool(file)
    sys.exit(bad)


if __name__ == "__main__":
    main()
