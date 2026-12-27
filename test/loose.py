# SPDX-License-Identifier: Apache-2.0
"""any instructions in any order, most of these beside a burst that still runs

a program gets written while a model runs it, so few threads wait for ever. then rtl runs it, and a
replay with clocks of rtl knows what it has to do
"""

import itertools
import random
import time
import traceback

import cover
import fuzz
import fuzz_run
from chip import asm
from compare import WIRE, Bench, Case, on_rtl, replay
from model import Model, Timing

END = 2400          # clocks of one run
NAMES = {f"a{i}": i for i in range(512)}        # a label for each address
KINDS = {"burst": 10, "write": 7, "read": 5, "coding": 4, "wire": 3, "delay": 4, "handler": 3, "guard": 2,
         "stop": 3, "sums": 5, "jump": 2, "loop": 1, "guess": 2, "claim": 1, "pin": 1, "memory": 2, "queue": 2,
         "spawn": 0.1, "tape": 0}


class Writer(Model):
    """writes an instruction as soon as some thread gets there"""

    def __init__(self, r, roots, delays, listener):
        super().__init__([None] * 512, {}, timing=Timing(3, r.choice([3, 5, 8]), r.random()))
        self.r, self.delays, self.listener = r, delays, listener
        self.part = 512 // roots
        self.lines = {}
        outs = r.sample(fuzz.OUTPUTS, len(fuzz.OUTPUTS))
        self.outs = [[outs.pop(), outs.pop()] for _ in range(roots)]
        self.left = [r.randint(30, self.part - 24) for _ in range(roots)]      # instructions to write

    def issue(self, th, c):
        self.write_at(th)
        super().issue(th, c)

    def holds_time(self, th):
        self.write_at(th)
        return super().holds_time(th)

    def write_at(self, th):
        at = th.pc & 511
        if self.code[at] is not None:
            return
        self.root = at // self.part
        self.at, self.th = at, th
        self.left[self.root] -= 1
        if self.left[self.root] < 0 or (at + 14) // self.part != self.root:
            self.close()
        else:
            self.note(at, next((x for x in (self.pick() for _ in range(20)) if x), "cut"))

    def note(self, at, text):
        op, _, rest = text.partition(" ")
        self.lines[at] = text
        self.code[at] = asm.encode(op, rest, NAMES)

    def close(self):
        """ends a thread, with its registers in shared memory"""
        n = self.root * 4
        for i, text in enumerate(["guard off", "idle", "cut", "mode", f"st x, [{n}]", f"st y, [{n + 1}]",
                                  f"st z, [{n + 2}]", "mov x, t", f"st x, [{n + 3}]", "halt"]):
            if self.at + i < 512 and self.code[self.at + i] is None:
                self.note(self.at + i, text)

    def rare(self, chance=0.02):
        return self.r.random() < chance

    def ahead(self, most=5):
        last = (self.root + 1) * self.part - 12
        return f"a{min(self.at + self.r.randint(1, most), max(last, self.at + 1))}"

    def pick(self):
        """an instruction, or none if it would wait for ever"""
        kinds = dict(KINDS)
        if self.root == 0 and self.listener:
            kinds["tape"] = 3
        th, r = self.th, self.r
        if th.word is not None:
            kinds["read"] = 14
        if not th.alone:
            kinds["cut"] = 3
        names, weights = zip(*kinds.items())
        return getattr(self, "a_" + r.choices(names, weights)[0])(r, th)

    # ---- bursts ----
    def endless(self, th):
        return th.run is not None and not th.run.puts and not any(e.claim for e in th.run.events)

    def a_burst(self, r, th):
        if self.endless(th) and not self.rare():
            return "idle"
        own_ck = self.wire_of(th, 5) == self.outs[self.root][1]
        trigs = r.choices(["p", "q", "now", "rise", "fall", "edge", "high"], [4, 3, 1, 1, 1, 1, 1],
                          k=r.choice([1, 1, 2, 2, 2]))
        claims = r.choice([0, 0, 0.3])
        events = []
        for t in trigs:
            acts = ["get"] * (r.random() < 0.45)
            if r.random() < 0.65:
                acts.append(r.choice(["put", "put", "put", "putn", "d0", "d1", "dz", "dcopy", "dflip"]))
            if own_ck and not th.mode.diff and r.random() < 0.4:
                acts.append(r.choice(["c0", "c1", "cz"]))
            if r.random() < claims:
                acts.append(r.choice(["is0", "is1", "isout", "ismatch", "issame", "isflip", "ispair"]))
            events.append(f"{t}: {' '.join(acts)}")
        stream = r.random() < 0.65
        clocks = sum({"p": th.r[3], "q": th.r[4], "now": 1}.get(t, 60) for t in trigs)
        most = 400 if stream else 250
        n = r.choice([n for n in (1, 2, 4, 8, 16, r.randint(1, 16)) if n * clocks <= most] or [1])
        return f"do {n} {'now ' * self.rare(0.1)}{'stream ' * stream}{{ {' ; '.join(events)} }}"

    def wire_of(self, th, shift):
        w = th.r[8] >> shift & 31
        return next((name for name in fuzz.OUTPUTS if asm.WIRES[name] == w), None)

    def a_stop(self, r, th):
        if th.run is None:
            return None
        return "idle" if self.endless(th) or r.random() < 0.5 else "sync"

    def a_write(self, r, th):
        full = th.out is not None and not (th.run and th.run.stream) or th.word is not None and th.run
        if full and not self.rare():
            return None
        pick = [f"mov io, {r.getrandbits(16)}",
                f"mov io, {r.choice([0, 0xFFFF, 'x', 'now', 'stat', 't', 'pins'])}",
                f"add io, {r.choice('xyzpq')}, {r.getrandbits(4)}", f"ld io, [my+{r.randint(0, 15)}]", f"jal io, a{self.at + 1}"]
        if self.queues[self.root] and th.alone:
            pick += [f"pull io, {self.root}"] * 2
        return r.choice(pick)

    def a_read(self, r, th):
        if th.word is None and not (th.run and th.run.gets) and not self.rare():
            return None
        v = r.choice("xyz")
        pick = [f"mov {v}, io", f"mov {v}, io", f"xor {v}, io, 5", f"add {v}, {r.choice('xyz')}, io",
                f"st io, [my+{r.randint(0, 15)}]",
                f"{r.choice(['bset', 'bclr'])} io, {r.randint(0, 7)}, {self.ahead()}",
                f"{r.choice(['beq', 'bne', 'blt', 'bge'])} io, {r.getrandbits(6)}, {self.ahead()}",
                f"crc io, {r.choice([1, 8])}, slot{r.randint(0, 1)}", "mov io, io", f"shl io, io, {r.randint(0, 9)}",
                f"claim io {r.choice(['set', 'clear'])} {r.randint(0, 7)}", f"dec io, {self.ahead()}"]
        if th.alone and len(self.queues[self.root]) < 16:
            pick += [f"push {self.root}, io"] * 2
        return r.choice(pick)
