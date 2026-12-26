# SPDX-License-Identifier: Apache-2.0
"""counts instruction fields that took effect in a model"""

from collections import Counter
from itertools import product

from model import AT_ONCE, Model

TRIG = ["", "now", "p", "q", "rise", "fall", "edge", "high"]
DATA = ["none", "put", "putn", "d0", "d1", "dz", "dcopy", "dflip"]
CLOCK = ["none", "c0", "c1", "cz"]
CLAIM = ["none", "is0", "is1", "isout", "ismatch", "issame", "isflip", "ispair"]
MODE = ["inv_in", "inv_ck", "inv_out", "lsb", "nrzi", "diff", "od", "sync", "limit", "stuff", "same", "tape"]
ALU = ["mov", "add", "sub", "and", "or", "xor", "shl", "shr", "rev", "par", "crc", "ld", "st"]
COND = ["equal", "not equal", "below", "not below", "bit set", "bit clear", "dec", "always"]
SYSTEM = ["halt", "fork", "cut", "solo", "push", "pull", "pin", "spawn", "jr", "jal", "irq", "idle", "sync", "tape"]
REG = ["x", "y", "z", "p", "q", "io", "t", "h", "pins", "mode", "guard", "id", "stat", "pc", "now", "zero"]
ENDS = ["held", "failed"]

# every value worth hitting, by field
SPACE = {
    "trigger and get": list(product(TRIG[1:], ["no get", "get"])),
    "trigger and data": list(product(TRIG[1:], DATA)),
    "trigger and clock": list(product(TRIG[1:], CLOCK)),
    "trigger and claim": list(product(TRIG[1:], CLAIM[1:], ENDS)),
    "mode and bit": list(product(MODE, ["put", "get"])),
    "stuff": list(range(1, 8)),
    "stop and stuff": list(product(["claim", "idle"], ["bit due", "some counted", "none counted"])),
    "count": list(range(1, 17)),
    "burst": ["first now", "stream", "one event", "two events"],
    "compute": [(f, s) for f, s in product(ALU, ["register", "number"])
                if (f, s) not in (("rev", "register"), ("crc", "register"), ("ld", "register"), ("st", "register"))],
    "target": REG[:6] + ["h", "pins", "mode", "guard"],
    "source": REG[:7] + ["pins"] + REG[11:],
    "branch": [(c, t) for c, t in product(COND, ["taken", "passed"]) if (c, t) != ("always", "passed")],
    "claim": list(product(COND[:6], ENDS)),
    "system": SYSTEM,
}


class Cover(Model):
    hits = {k: Counter() for k in SPACE}

    def hit(self, field, value):
        self.hits[field][value] += 1

    def do(self, th, w, c):
        super().do(th, w, c)
        b = th.run
        self.hit("count", b.n)
        for name, on in zip(SPACE["burst"], (b.first, b.stream, len(b.events) == 1, len(b.events) == 2)):
            if on:
                self.hit("burst", name)

    def port(self, th, c):
        b, m, guard = th.run, th.mode, th.r[10]
        e, first = b.events[b.at], b.first
        ok = super().port(th, c)
        if not ok and e.claim == 5 and e.trig in (4, 5, 6) and not (first or m.limit or guard & 64):
            self.hit("trigger and claim", (TRIG[e.trig], "issame", "failed"))
        return ok

    def fire(self, th, b, e, inp, ck, c):
        first = b.at == 0 and b.round == 0 and self.code[th.pc - 1] >> 29 == 1
        trig, m = TRIG[AT_ONCE if first else e.trig], th.mode
        ok = super().fire(th, b, e, inp, ck, c)
        if e.claim:
            self.hit("trigger and claim", (trig, CLAIM[e.claim], ENDS[not ok]))
        if not ok:
            return ok
        self.hit("trigger and get", (trig, ["no get", "get"][e.get]))
        self.hit("trigger and data", (trig, DATA[e.data]))
        self.hit("trigger and clock", (trig, CLOCK[e.ck]))
        for bit, on in (("put", e.data in (1, 2)), ("get", e.get)):
            for name in MODE if on else ():
                if getattr(m, name):
                    self.hit("mode and bit", (name, bit))
        if m.stuff:
            self.hit("stuff", m.stuff)
        return ok

    def stop(self, th, how):
        n = th.mode.stuff
        if n:
            self.hit("stop and stuff", (how, "bit due" if th.count >= n else "some counted" if th.count
                                        else "none counted"))

    def lose(self, th, c):
        self.stop(th, "claim")
        super().lose(th, c)

    def compute(self, th, w, c):
        fn, num = w >> 26 & 15, w >> 25 & 1
        self.hit("compute", (ALU[fn], ["register", "number"][num]))
        self.hit("source", REG[w >> 17 & 15])
        if not num:
            self.hit("source", REG[w & 7])
        if fn != 12:
            self.hit("target", REG[w >> 21 & 15])
        super().compute(th, w, c)

    def branch(self, th, w, c):
        cond, at = COND[w >> 26 & 7], th.pc
        super().branch(th, w, c)
        if w >> 29 & 1:
            self.hit("claim", (cond, ENDS[th.pc != at + 1]))
        else:
            self.hit("branch", (cond, "passed" if th.pc == at + 1 and cond != "always" else "taken"))

    def system(self, th, w, c):
        self.hit("system", SYSTEM[w >> 26 & 15])
        if w >> 26 & 15 == 11 and th.run:
            self.stop(th, "idle")
        super().system(th, w, c)


def table(hits):
    """share of values hit in each field, and what is missing"""
    for field, space in SPACE.items():
        miss = [" ".join(v) if isinstance(v, tuple) else str(v) for v in space if not hits[field][v]]
        yield f"{field} {len(space) - len(miss)} of {len(space)}" + (f", missing {', '.join(miss)}" if miss else "")
