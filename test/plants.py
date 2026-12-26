# SPDX-License-Identifier: Apache-2.0
"""wrong behaviours for a copy of a reference model, random programs have to catch each"""

import os

import model

# name, text in model.py and what replaces it
PLANTS = {
    "edges sample in as they come": ("old if edge else inp", "inp"),
    "high waits one clock more": ("full = since - 1 + th.r[P]", "full = since + th.r[P]"),
    "limit one clock late": ("over = edge and m.limit and overdue", "over = edge and m.limit and now > due"),
    "issame ignores what is between edges": ("moved = edge and e.claim == ISSAME and old != th.last", "moved = False"),
    "late event moves time": ("at = due if (fires and not edge or over)", "at = due if over"),
    "delays go on from an old event": ("or over) and not stale else now", "or over) else now"),
    "late is never set": ("not m.tape:\n            th.late = 1", "not m.tape:\n            pass"),
    "guard at wrong level": ("== r[GUARD] >> 5 & 1\n", "!= r[GUARD] >> 5 & 1\n"),
    "nrzi keeps on 0": ("put = mine if put else 1 - mine", "put = 1 - mine if put else mine"),
    "low bit always last": ("at = b.round if m.lsb else", "at = b.round if False else"),
    "stuffed bit is not counted": ("not b.extra else 1\n", "not b.extra else 0\n"),
    "stuffing one bit late": ("bool(m.stuff and th.count >= m.stuff)", "bool(m.stuff and th.count > m.stuff)"),
    "a failure forgets a count": ("th.blocked = None, True, False\n", "th.blocked, th.count = None, True, False, 0\n"),
    "idle forgets a count": ("th.word = None, failed, None, None", "th.word, th.count = None, failed, None, None, 0"),
    "stuffing without bits": (" >= m.stuff and b.counter is not None", " >= m.stuff"),
    "sync adds p": ("b.due, b.at = now + r[Q]", "b.due, b.at = now + r[P]"),
    "open drain drives high": ("None if od and high else v ^ inv", "v ^ inv"),
    "last copy keeps its pins": ("self.end(x)\n                    th.pending = {}\n", "self.end(x)\n"),
    "highest slot goes on": ("min(th.family, key", "max(th.family, key"),
    "release reads low": ("th.level = (1 if v is None", "th.level = (0 if v is None"),
    "crc drops its last bit": ("poly, va, vb & 15)", "poly, va, (vb & 15) - 1)"),
    "dec stops at 0": ("            a != 1, True][cond]", "            a != 0, True][cond]"),
    "rev off by one": ("return reverse(a) >> (b & 15)", "return reverse(a) >> (b + 1 & 15)"),
    "a word keeps no high bits": ("th.word = b.word >> b.n << b.n | b.got", "th.word = b.got"),
    "tape starts one clock late": ('t["at"], t["speed"] = t["mark"]', 't["at"], t["speed"] = t["mark"] + 40'),
}


def planted(name):
    old, new = PLANTS[name]
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.py")) as f:
        text = f.read()
    assert text.count(old) == 1, f"{name} matches {text.count(old)} times"
    space = {"__name__": "planted"}
    exec(compile(text.replace(old, new), name, "exec"), space)
    return space["Model"]
