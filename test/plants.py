# SPDX-License-Identifier: Apache-2.0
"""wrong behaviours for a copy of a reference model, random programs have to catch each"""

import os

import model

# name, text in model.py and what replaces it
PLANTS = {
    "edges sample in as they come": ("            inp = old  ", "            pass  "),
    "high waits one clock more": ("return max(since - 1 + th.r[P]", "return max(since + th.r[P]"),
    "limit one clock late": ("over = m.limit and now >= b.due", "over = m.limit and now > b.due"),
    "issame ignores what is between edges": ("if e.claim == ISSAME and old != th.last:", "if False:"),
    "late event moves time": ("                th.late = 1\n            th.t = b.due",
                              "                th.late = 1\n            th.t = now"),
    "late is never set": ("                th.late = 1\n            th.t = b.due", "                pass\n            th.t = b.due"),
    "guard at wrong level": ("== r[GUARD] >> 5 & 1:", "!= r[GUARD] >> 5 & 1:"),
    "nrzi keeps on 0": ("put = mine if put else 1 - mine", "put = 1 - mine if put else mine"),
    "low bit always last": ("at = b.round if m.lsb else", "at = b.round if False else"),
    "stuffed bit is not counted": ("not extra else 1\n", "not extra else 0\n"),
    "stuffing one bit late": ("extra = m.stuff and th.count >= m.stuff", "extra = m.stuff and th.count > m.stuff"),
    "sync adds p": ("b.due, b.at = now + r[Q]", "b.due, b.at = now + r[P]"),
    "open drain drives high": ("if th.mode.od and v == 1 and not raw:", "if False:"),
    "last copy keeps its pins": ("self.end(x)\n                    th.pending = {}\n", "self.end(x)\n"),
    "highest slot goes on": ("min(th.family, key", "max(th.family, key"),
    "release reads low": ("th.level = 1 if v is None else v", "th.level = 0 if v is None else v"),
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
