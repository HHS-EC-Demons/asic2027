# SPDX-License-Identifier: Apache-2.0
"""random programs, a seed picks everything

one image holds several unrelated threads. each owns its output wires, 12 shared words
and a queue, so a difference on one of these points at one thread
"""

import random
import re

from chip import asm
from compare import POLYS, WIRE, Case

INPUTS = ["ui0", "ui1", "ui2", "ui3"] + [f"uio{i}" for i in range(8)]
OUTPUTS = [f"uo{i}" for i in range(6)] + [f"uio{i}" for i in range(8)]
LENGTH = 5000       # clocks of input waves
AFTER = 1500        # clocks for programs to finish

# what a thread is made of, by profile
PROFILES = {
    "code": dict(compute=6, memory=3, skip=3, loop=2, queue=2, call=2, pin=1, timed=2, edges=1, wires=1),
    "bursts": dict(compute=1, timed=6, edges=5, high=2, guard=1, loop=1, delays=2, stream=2, stopped=1, wires=1),
    "coding": dict(compute=1, timed=6, edges=4, stream=2, stopped=3, coding=5, delays=1, wires=1),
    "guesses": dict(compute=1, memory=1, timed=2, edges=2, guess=5, delays=2, spawn=2),
    "tape": dict(compute=1, timed=3, edges=2, coding=1),
    "idle": dict(compute=1, timed=5, edges=4, high=3, guard=1, stream=1, coding=2, delays=2),
}


def wave(r, wire, level, delays):
    """clocks and levels of one wire, in one of several styles"""
    style = r.choice(["slow", "fast", "clock", "mixed", "few", "near"])
    lo, hi = {"slow": (40, 400), "fast": (2, 40), "mixed": (1, 200), "few": (300, 1500)}.get(style, (0, 0))
    period = r.randint(5, 120)
    k, out = r.randint(10, 200), []
    while k < LENGTH and len(out) < 250:
        level ^= 1
        out.append((k, WIRE[wire], level))
        if style == "near":         # an edge just as a delay ends
            k += max(1, r.choice(delays) + r.randint(-2, 2))
        else:
            k += period if style == "clock" else r.randint(lo, hi)
    return out


class Root:
    """one random thread"""

    def __init__(self, r, n, profile, outs, width):
        self.r, self.n, self.outs, self.width = r, n, outs, width
        self.kinds = PROFILES[profile]
        self.lines, self.tail = [], []
        self.labels = 0
        self.modes = []

    def put(self, *lines):
        self.lines += lines

    def label(self):
        self.labels += 1
        return f"r{self.n}_{self.labels}"

    def text(self, blocks, profile):
        r = self.r
        self.end = self.label()
        self.put(f"r{self.n}: wire ck=ui4", f"mov h, {self.end}", "do 1 { rise: }")
        for v in "xyz":
            self.put(f"mov {v}, {r.getrandbits(16)}")
        self.wires()
        self.delays()
        names, weights = zip(*self.kinds.items())
        for i in range(blocks):
            if profile == "idle" and i == 1:
                self.put("sync", f"pull z, {self.n}")
            getattr(self, r.choices(names, weights)[0])()
        self.put(f"{self.end}: guard off", "sync")
        for i, v in enumerate(["x", "y", "z", "t"]):
            if v == "t":
                self.put("mov x, t")
            self.put(f"st {'x' if v == 't' else v}, [{self.n * 4 + i}]")
        self.put("halt")
        return "\n".join(self.lines + self.tail) + "\n"

    # ---- settings ----
    def wires(self):
        r = self.r
        data, clock = r.sample(INPUTS + [f"net{r.randrange(4)}"], 2)
        if r.random() < 0.2:
            clock = data
        if len(self.outs) > 1 and self.outs[1] != "uo5" and r.random() < 0.4:     # ui5 belongs to a host
            clock = self.outs[1]
        self.out, self.own_ck = self.outs[0], clock in self.outs[1:]
        if self.n < 4 and r.random() < 0.25:
            self.out = f"net{self.n}"
            data = r.choice([data, self.out])
        self.put(f"wire in={data} ck={clock} out={self.out}")

    def delays(self):
        r = self.r
        long, short = r.randint(40, 300), r.choice([1, 2, 3, r.randint(4, 40), r.randint(40, 200)])
        if r.random() < 0.5:
            long, short = short, long
        self.p, self.q = long, short
        self.put(f"mov p, {long}", f"mov q, {short}")

    def coding(self):
        r = self.r
        # diff drives ck, so only with a ck of its own
        pick = [m for m in ("inv_in", "inv_ck", "inv_out", "lsb", "nrzi", "diff", "od", "sync", "limit")
                if r.random() < 0.25 and (m != "diff" or self.own_ck)]
        if r.random() < 0.4:
            pick += [f"stuff={r.randint(1, 7)}"] + ["same"] * r.randint(0, 1)
        self.modes = pick
        self.put("mode " + " ".join(pick))

    # ---- compute ----
    def value(self):
        r = self.r
        return r.choice([r.getrandbits(16), r.getrandbits(4), "x", "y", "z", 1 << r.randint(0, 15), 0xFFFF])

    def compute(self, n=None):
        r = self.r
        for _ in range(n or r.randint(1, 4)):
            op = r.choice(["mov", "add", "sub", "and", "or", "xor", "shl", "shr", "shift", "rev", "par", "crc"])
            a, b = r.choice("xyz"), r.choice("xyzpq")
            if op == "mov":
                self.put(f"mov {a}, {self.value()}")
            elif op in ("shl", "shr"):
                self.put(f"{op} {a}, {b}, {r.randint(0, 15)}")
            elif op == "shift":
                self.put(f"{r.choice(['shl', 'shr'])} {a}, {b}, {r.choice('xyz')}")
            elif op == "rev":
                self.put(f"rev {a}, {b}, {r.randint(1, 16)}")
            elif op == "crc":
                self.put(f"crc {b}, {r.choice([1, 8])}, slot{r.randint(0, 1)}{r.choice(['', ', wide'])}")
            else:
                self.put(f"{op} {a}, {b}, {self.value()}")

    def memory(self):
        r = self.r
        v, at = r.choice("xyz"), r.choice([f"my+{r.randint(0, 15)}", f"{64 + self.n * 8 + r.randint(0, 7)}"])
        self.put(f"st {v}, [{at}]")
        self.compute(1)
        self.put(f"ld {r.choice('xyz')}, [{at}]")

    def skip(self):
        r, over = self.r, self.label()
        if r.random() < 0.3:        # equal for once
            v, n = r.choice("xyz"), r.getrandbits(13)
            self.put(f"mov {v}, {n}", f"{r.choice(['beq', 'bne'])} {v}, {n}, {over}")
        elif r.random() < 0.5:
            self.put(f"{r.choice(['bset', 'bclr'])} {r.choice('xyzpq')}, {r.randint(0, 15)}, {over}")
        else:
            self.put(f"{r.choice(['beq', 'bne', 'blt', 'bge'])} {r.choice('xyz')}, "
                     f"{r.choice([r.getrandbits(13), r.getrandbits(3)])}, {over}")
        self.compute()
        self.put(f"{over}: xor x, 1")

    def loop(self):
        """body keeps z, which counts rounds"""
        top = self.label()
        self.put(f"mov z, {self.r.randint(1, 4)}", f"{top}: add y, x")
        self.timed(keep="xy")
        self.put(f"dec z, {top}")

    def queue(self):
        r = self.r
        n = r.randint(1, 5)
        for _ in range(n):
            self.put(f"push {self.n}, {r.choice('xyz')}")
            self.compute(1)
        for _ in range(n):
            self.put(f"pull {r.choice('xyz')}, {self.n}")

    def call(self):
        r, sub, over = self.r, self.label(), self.label()
        self.put(f"jal z, {sub}", f"jmp {over}", f"{sub}: xor y, {r.getrandbits(16)}", "jr z",
                 f"{over}: mov z, y", r.choice(["irq", "add y, pc, z", "and z, stat, 16", "sub y, zero, x",
                                               "mov y, id", "xor y, pins, 5", "mov y, now", "mov y, z"]))

    def pin(self):
        r = self.r
        self.put(f"pin {self.out}, {r.choice(['low', 'high', 'off'])}")
        self.compute(1)

    # ---- bursts ----
    def event(self, trig, claims=0.0):
        r, acts = self.r, []
        if r.random() < 0.4:
            acts.append("get")
        if r.random() < 0.6:
            acts.append(r.choice(["put", "put", "putn", "d0", "d1", "dz", "dcopy", "dflip"]))
        if self.own_ck and "diff" not in self.modes and r.random() < 0.4:
            acts.append(r.choice(["c0", "c1", "cz"]))
        if r.random() < claims:
            acts.append(r.choice(["is0", "is1", "isout", "ismatch", "issame", "isflip", "ispair"]))
        return f"{trig}: {' '.join(acts)}"

    def rounds(self, clocks, most=600):
        """a count short enough to finish"""
        return self.r.choice([n for n in (1, 2, 4, 8, 16, self.r.randint(1, 16)) if n * clocks <= most] or [1])

    def burst(self, events, clocks, keep="xyz", claims=False):
        r = self.r
        body = " ; ".join(events)
        after = self.label()
        if claims:
            self.put(f"mov h, {after}")
        if any(a in body for a in ("put", "ismatch")):
            self.put(f"mov io, {r.getrandbits(16)}")
        now = "now " if r.random() < 0.06 else ""
        self.put(f"do {self.rounds(clocks)} {now}{{ {body} }}")
        if "get" in body:
            self.put(f"mov {r.choice(keep)}, io")
        if claims:
            self.put("sync", f"{after}: mov h, {self.end}")

    def timed(self, keep="xyz"):
        r = self.r
        claims = r.choice([0, 0, 0.5])
        trigs = [r.choice("pq")] + r.choice([[], ["p"], ["q"], ["p"], ["q"], ["now"]])
        self.burst([self.event(t, claims) for t in trigs], sum({"p": self.p, "q": self.q, "now": 1}[t] for t in trigs),
                   keep, claims)

    def edges(self):
        r = self.r
        limit = "limit" in self.modes
        claims = r.choice([0, 0.5]) or limit
        trigs = [r.choice(["rise", "fall", "edge"]), r.choice(["rise", "fall", "edge", "p", "q"])]
        r.shuffle(trigs)
        self.burst([self.event(t, claims) for t in trigs[:r.randint(1, 2)]], 150, claims=claims)

    def high(self):
        r = self.r
        claims = r.choice([0, 0.5])
        self.burst([self.event("high", claims), self.event(r.choice(["p", "q", "fall", "edge"]), claims)]
                   [:r.randint(1, 2)], 200, claims=claims)

    def guard(self):
        r, after = self.r, self.label()
        self.put(f"mov h, {after}", f"guard {r.choice(INPUTS)} {r.choice(['low', 'high'])}")
        r.choice([self.timed, self.edges])()
        self.put(f"{after}: guard off", f"mov h, {self.end}")

    def stream(self):
        r = self.r
        n = r.choice([4, 8, 8, 16])
        trig = "p" if self.p * n > 200 else "q"
        if self.p * n <= 200 and self.q * n <= 200:
            return self.timed()
        kind = r.choice(["out", "out", "in", "in", "both"])
        if kind == "both":
            return self.both(n, trig)
        if kind == "out":
            self.put(f"mov io, {r.getrandbits(16)}", f"do {n} stream {{ {trig}: put }}")
            for _ in range(r.randint(1, 3)):
                self.put(f"mov io, {r.getrandbits(16)}")
            return self.put(r.choice(["sync", "sync", "sync", "idle"]))
        after = self.label()
        self.put(f"mov h, {after}", f"do {n} stream {{ {trig}: get {r.choice(['', '', 'is0', 'issame', 'isflip'])} }}")
        for _ in range(r.randint(1, 3)):
            self.put(f"mov {r.choice('xyz')}, io", "add y, x")
        self.spin()
        self.put("idle", f"{after}: mov h, {self.end}", "do 1 { edge: }")

    def spin(self):
        """some time beside a burst"""
        if self.r.random() < 0.3:
            at = self.label()
            self.put(f"mov z, {self.r.randint(1, 60)}", f"{at}: dec z, {at}")

    def stopped(self):
        """a stream that ends at about any time, maybe with a stuffed bit due, and bursts after"""
        r, after = self.r, self.label()
        self.modes = [m for m in ("lsb", "nrzi", "limit") if r.random() < 0.2] + [f"stuff={r.choice([1, 1, 2, 2, 3, 5])}"]
        self.modes += ["same"] * (r.random() < 0.3)
        trig = r.choice(["p", "p", "q", "edge", "high"])
        self.put("sync", "mode " + " ".join(self.modes), f"mov h, {after}")
        if r.random() < 0.3:
            self.put(f"guard {r.choice(INPUTS)} {r.choice(['low', 'high'])}")
        bit = r.choice(["put", "put", "get"])
        self.put(f"mov io, {r.choice([0, 0xFFFF, 0xFFFF, r.getrandbits(16)])}", f"do 16 stream {{ {trig}: {bit} }}",
                 f"mov z, {r.randint(1, 80)}", f"{after}_s: dec z, {after}_s")
        if bit == "get" or r.random() < 0.7:
            self.put("idle")
        else:
            self.put("mov io, 0", "sync")
        self.put(f"{after}: guard off", f"mov h, {self.end}", f"do {r.randint(1, 3)} {{ p: d0 ; q: d1 }}",
                 f"mov io, {r.getrandbits(16)}", f"do {r.randint(1, 8)} {{ {r.choice('pq')}: put }}")

    def both(self, n, trig):
        """a stream that sends and receives, with words read and written soon or late"""
        r, after = self.r, self.label()
        body = r.choice([f"{trig}: put ; {trig}: get", f"{trig}: get put", f"{trig}: put ; {trig}: get issame"])
        self.put(f"mov h, {after}", f"mov io, {r.getrandbits(16)}", f"do {n} stream {{ {body} }}",
                 f"mov io, {r.getrandbits(16)}")
        for _ in range(r.randint(1, 3)):
            self.spin()
            if r.random() < 0.9:
                self.put(f"mov {r.choice('xy')}, io")
            self.put(f"mov io, {r.getrandbits(16)}")
        self.put(r.choice(["sync", "idle"]), f"{after}: mov h, {self.end}")

    # ---- guesses ----
    def guess(self):
        r = self.r
        if self.width < 2:
            return self.timed()
        after = self.label()
        self.put(f"mov h, {after}", "sync", f"fork {r.randint(2, self.width)}")
        if r.random() < 0.6:
            self.put(f"shl y, x, {r.randint(0, 5)}", f"add {r.choice('pq')}, y, {r.randint(20, 120)}")
        for _ in range(r.randint(1, 3)):
            trig = r.choice(["p", "q", "rise", "fall", "edge"])
            other = r.choice(["p", "q"])
            body = [self.event(trig, 0.6), self.event(other, 0.4)][:r.randint(1, 2)]
            if any("put" in e or "ismatch" in e for e in body):
                self.put(f"mov io, {r.getrandbits(16)}")
            self.put(f"do {r.randint(1, 3)} {{ {' ; '.join(body)} }}")
            if any("get" in e for e in body):
                self.put("mov z, io")
            if r.random() < 0.3:
                at = r.randint(0, 15)
                self.put(f"st {r.choice('xz')}, [my+{at}]", f"ld z, [my+{at}]")
            if r.random() < 0.3:
                self.put(f"claim {r.choice(['x != ' + str(r.randint(0, 3)), 'x < 3', 'x >= 1', 'z set 0', 'z clear 0'])}")
        # a lower x waits less, so one winner is certain
        self.put("shl z, x, 6", "add p, z, 60", "do 1 { p: }", "sync",
                 r.choice(["cut", f"claim x == {r.randint(0, 1)}"]), "solo", f"{after}: mov h, {self.end}")
        self.delays()

    def spawn(self):
        r = self.r
        if self.width < 2 or self.tail or self.own_ck or len(self.outs) < 2:
            return self.compute()
        self.width -= 1
        child, over = self.label(), self.label()
        self.put(f"spawn {child}", f"push {self.n}, x")
        self.tail += [f"{child}: mov h, {over}", f"wire in={r.choice(INPUTS)} out={self.outs[-1]}",
                      f"do {r.randint(1, 8)} {{ {r.choice('pq')}: get {r.choice(['', 'dflip', 'is0'])} }}",
                      "xor y, io", f"{over}: push {self.n}, y", "halt"]


class Listener(Root):
    """a thread that hears a recording, its results are words because its pins have no exact time"""

    def text(self, blocks, profile):
        r = self.r
        self.end = self.label()
        self.bit = tape_bit(self.seed)
        self.speeds = [s for s in (1, 2, 4, 8, 16) if s * 5 <= self.bit]
        self.put(f"r{self.n}: wire ck=ui4", f"mov h, {self.end}", "do 1 { rise: }",
                 f"mov p, {r.randint(1, 2500)}", "mark ui0", "do 1 { p: }", "mov x, 0", "mov y, 0")
        if r.random() < 0.3:
            self.put("sync", "mark ui0", "do 1 { p: }")
        self.options()
        for _ in range(r.randint(1, 2)):
            self.put(f"rewind {r.choice(self.speeds)}")
            for _ in range(r.randint(1, 2)):
                r.choice([self.frame, self.frame, self.rates])()
            if r.random() < 0.3:
                self.flow()
            if r.random() < 0.3:
                self.put("mark ui0")
        self.put(f"{self.end}: mode", *[f"st {v}, [{self.n * 4 + i}]" for i, v in enumerate("xyz")], "halt")
        return "\n".join(self.lines) + "\n"

    def options(self):
        r = self.r
        flip = ["inv_in", "inv_ck"] if r.random() < 0.3 else []
        self.put(f"wire in=tape{r.randint(0, 3)} ck=tape{r.randint(0, 3)}",
                 "mode tape " + " ".join(flip + ["lsb"] * r.randint(0, 1) + ["nrzi"] * (r.random() < 0.2)))

    def frame(self):
        r, after = self.r, self.label()
        claim = r.choice(["", "", "is0", "is1", "issame", "isflip"])
        self.put(f"mov h, {after}", f"mov p, {self.bit}", f"mov q, {self.bit // 2}",
                 f"do 1 {{ {r.choice(['rise', 'fall', 'edge'])}: ; q: get }}", f"push {self.n}, io",
                 f"do {r.randint(1, 16)} {{ p: get {claim} }}", f"push {self.n}, io",
                 f"{after}: mov h, {self.end}")

    def flow(self):
        """a stream, tape stops while a word waits to be read"""
        r, after = self.r, self.label()
        self.put(f"mov h, {after}", f"mov p, {self.bit}", "do 1 { edge: }", f"do {r.randint(1, 16)} stream {{ p: get }}")
        self.put(*[f"push {self.n}, io"] * r.randint(1, 3), "idle", f"{after}: mov h, {self.end}")

    def rates(self):
        """copies try rates apart by a factor of 2"""
        r, after = self.r, self.label()
        self.put(f"mov h, {after}", f"fork {min(self.width, 4)}", f"mov p, {self.bit // 4}", "shl p, p, x",
                 "do 1 { edge: ; p: get }", f"do {r.randint(2, 6)} {{ p: issame ; p: get }}", "mov y, io",
                 "shl z, x, 7", "add p, z, 90", "do 1 { p: }", "cut", f"push {self.n}, y",
                 f"{after}: mov h, {self.end}", "solo", f"push {self.n}, x")


class Waker(Root):
    """lets every other thread go on after a long wait"""

    def text(self, blocks, profile):
        r, n = self.r, self.r.randint(4, 8)
        self.put(f"r{self.n}: wire ck=ui4", "do 1 { rise: }", f"mov p, {quiet(self.seed) // n}", f"do {n} {{ p: }}")
        for i in r.sample(range(1, 8), 7):
            self.put(f"push {i}, x", f"mov q, {r.randint(1, 200)}", "do 1 { q: }")
        self.put("halt")
        return "\n".join(self.lines) + "\n"


def quiet(seed):
    """clocks without events, around and above 65536"""
    r = random.Random(f"quiet {seed}")
    return r.choice([r.randint(65000, 67500), r.randint(65000, 67500), r.randint(65000, 200000)])


def by_tape(difference):
    """whether speed of play decides this result, only thread 0 of an image listens"""
    return difference.startswith(("alive", "path", "solo", "late", "queue 0", "mem 0 ", "mem 1 ", "mem 2 ", "mem 3 "))


def tape_bit(seed):
    return random.Random(f"bit {seed}").randint(24, 120)


def frames(r, wire, level, bit):
    """levels that last whole bits, with gaps of any length"""
    k, out = r.randint(10, 200), []
    while k < LENGTH:
        level ^= 1
        out.append((k, WIRE[wire], level))
        k += bit * r.choice([1, 1, 1, 2, 2, 3, 4]) + (r.randint(0, 5 * bit) if r.random() < 0.1 else 0)
    return out


def image(seed, profile, most=6):
    """assembly text for one image, and how many threads a host starts"""
    r = random.Random(f"{profile} {seed}")
    n = r.randint(5, 8)
    outs = r.sample(OUTPUTS, len(OUTPUTS))
    width = [1] * n
    if profile == "tape":
        width[0] += 3
    for _ in range(16 - sum(width)):
        width[r.randrange(n)] += 1
    text = ""
    for i in range(n):
        mine = [outs.pop() for _ in range(r.randint(1, 2) if len(outs) > n - i else 1)]
        kind = {"tape": Listener, "idle": Waker}.get(profile, Root) if i == 0 else Root
        root = kind(r, i, profile, mine, width[i])
        root.seed = seed
        text += root.text(r.randint(3, most), profile)
    return text, n


def polys(seed):
    r = random.Random(f"poly {seed}")
    return POLYS if r.random() < 0.3 else (r.getrandbits(32), r.getrandbits(32))


def waves(seed, profile, turn, text):
    r = random.Random(f"{profile} {seed} {turn}")
    delays = [int(x) for x in re.findall(r"mov [pq], (\d+)", text)]
    ui, uio = r.getrandbits(4), r.getrandbits(8)
    out = [(0, WIRE["ui4"], 1)]
    for w in INPUTS:
        level = (uio | ui << 8) >> WIRE[w] & 1
        slow = profile == "tape" and w[:2] == "ui" and w[2] != "o"
        mine = frames(r, w, level, tape_bit(seed)) if slow else wave(r, w, level, delays)
        out += mine
        if profile == "idle":
            level ^= len(mine) & 1
            out += [(k + quiet(seed) - 100, w, v) for k, w, v in wave(r, w, level, delays)]
    return ui, uio, out


def case(seed, profile, turn):
    text, n = image(seed, profile)
    try:
        prog = asm.assemble(text, f"{profile} {seed}")
    except asm.AsmError:        # one in 2000 is too long
        text, n = image(seed, profile, 4)
        prog = asm.assemble(text, f"{profile} {seed}")
    ui, uio, changes = waves(seed, profile, turn, text)
    return Case(prog, changes, starts=[prog.labels[f"r{i}"] for i in range(n)], ui=ui, uio=uio,
                end=LENGTH + AFTER + (quiet(seed) if profile == "idle" else 0), mem=[(0, 4 * n)], polys=polys(seed), peek=True)
