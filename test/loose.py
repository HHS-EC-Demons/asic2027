# SPDX-License-Identifier: Apache-2.0
"""any instructions in any order, most of these beside a burst that still runs, and a host at work

a program gets written while a model runs it, so few threads wait for ever. then rtl runs it, and a
replay with clocks of rtl knows what it has to do
"""

import itertools
import random
import re
import time
import traceback
from collections import Counter

import cover
import fuzz
import fuzz_run
from chip import asm
from compare import WIRE, Case, on_rtl, replay, steps
from model import Model, Timing

END = 2400          # clocks of one run
NAMES = {f"a{i}": i for i in range(512)}        # a label for each address
KINDS = {"burst": 10, "write": 7, "read": 5, "coding": 4, "wire": 3, "delay": 4, "handler": 3, "guard": 2,
         "stop": 3, "sums": 5, "jump": 2, "loop": 1, "guess": 2, "claim": 1, "pin": 1, "memory": 2, "queue": 2,
         "spawn": 0.1, "tape": 0}
HOST = {"reg": 8, "dmem_rd": 4, "dmem_wr": 4, "push": 4, "pull": 3, "start": 3, "imem": 3, "stop": 1.5, "irq_clr": 1,
        "poly": 1}


class Writer(Model):
    """writes an instruction as soon as some thread gets there"""

    def __init__(self, r, roots, delays, listeners):
        super().__init__([None] * 512, {}, timing=Timing(3, r.choice([3, 5, 8]), r.random()))
        self.r, self.delays, self.listeners = r, delays, listeners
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
        if self.root < self.listeners:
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

    # ---- settings, on any clock of a burst ----
    def a_coding(self, r, th):
        own_ck = self.wire_of(th, 5) == self.outs[self.root][1]
        pick = [m for m in ("inv_in", "inv_ck", "inv_out", "lsb", "nrzi", "diff", "od", "sync", "limit")
                if r.random() < 0.2 and (m != "diff" or own_ck)]
        if r.random() < 0.5:
            pick += [f"stuff={r.choice([1, 2, 2, 3, 3, r.randint(1, 7)])}"] + ["same"] * r.randint(0, 1)
        if self.root < self.listeners and r.random() < 0.6:
            pick.append("tape")
        return "mode " + " ".join(pick)

    def a_wire(self, r, th):
        data, clock = r.choices(fuzz.INPUTS + [f"net{r.randrange(4)}"], k=2)
        if self.root < self.listeners and r.random() < 0.7:
            data, clock = r.choices([f"tape{i}" for i in range(4)], k=2)
        mine, spare = self.outs[self.root]
        if r.random() < 0.3 and spare != "uo5":         # ui5 belongs to a host
            clock = spare
        if self.root < 4 and r.random() < 0.3:
            mine = f"net{self.root}"
        if r.random() < 0.2:
            data = mine if mine[:2] != "uo" else data
        return f"wire in={data} ck={clock} out={mine}"

    def a_delay(self, r, th):
        v = r.choice("pq")
        small = [x for i, x in enumerate("xyzpq") if 0 < th.r[i] < 150]
        return r.choice([f"mov {v}, {r.choice([*self.delays, r.randint(0, 4), r.randint(1, 60)])}"] * 3
                        + [f"mov {v}, {x}" for x in small] + [f"xor {v}, {x}, {r.randint(1, 7)}" for x in small])

    def a_handler(self, r, th):
        return f"mov h, {self.ahead(12)}"

    def a_guard(self, r, th):
        return r.choice(["guard off", f"guard {r.choice(fuzz.INPUTS)} {r.choice(['low', 'high'])}"])

    # ---- all else ----
    def a_sums(self, r, th):
        v, a, b = (r.choice(x) for x in ("xyz", "xyzpq", "xyz"))
        n = r.choice([r.getrandbits(16), r.getrandbits(4), "x", "y", "z"])
        return r.choice([
            f"mov {v}, {r.choice(['t', 'now', 'stat', 'pins', 'pc', 'id', 'zero', 'p', 'q', str(n)])}",
            f"add {v}, {r.choice(['t', 'now', 'stat', 'pins'])}, {b}",
            f"{r.choice(['add', 'sub', 'and', 'or', 'xor', 'par'])} {v}, {a}, {n}",
            f"{r.choice(['shl', 'shr'])} {v}, {a}, {r.choice([r.randint(0, 15), b])}",
            f"rev {v}, {a}, {r.randint(1, 16)}",
            f"crc {a}, {r.choice([1, 8])}, slot{r.randint(0, 1)}{r.choice(['', ', wide'])}"])

    def a_jump(self, r, th):
        a, n = r.choice(["x", "y", "z", "stat", "now", "t", "pins"]), r.choice([r.getrandbits(13), th.r[0] & 0x1FFF])
        return r.choice([f"{r.choice(['beq', 'bne', 'blt', 'bge'])} {a}, {n}, {self.ahead()}",
                         f"{r.choice(['bset', 'bclr'])} {a}, {r.randint(0, 15)}, {self.ahead()}",
                         f"jmp {self.ahead()}", f"jal {r.choice('xyz')}, {self.ahead()}"]
                        + [f"jr {'xyz'[i]}, {self.ahead(2)}" for i in range(3) if th.r[i] < 4])

    def a_loop(self, r, th):
        back = max(self.root * self.part, self.at - r.randint(1, 6))
        small = [v for i, v in enumerate("xyz") if 0 < th.r[i] < 5]
        return f"dec {r.choice(small)}, a{back}" if small else f"mov {r.choice('xyz')}, {r.randint(1, 4)}"

    def a_guess(self, r, th):
        n = r.choice([2, 2, 3, 4, 5])
        if self.endless(th) or not th.alone or self.free(n - 1) is None:
            return None
        return f"fork {n}"

    def a_cut(self, r, th):
        return r.choice(["cut", "cut", "solo", *[f"claim x {r.choice(['==', '!=', '<', '>='])} {r.randint(0, 2)}"] * 3])

    def a_claim(self, r, th):
        n = r.choice([0, 1, 2, r.getrandbits(13)])
        return r.choice([f"claim {r.choice('xyz')} {r.choice(['==', '!=', '<', '>='])} {n}", "fail", "cut",
                         f"claim {r.choice(['stat', 'pins', 'now'])} {r.choice(['set', 'clear'])} {r.randint(0, 15)}"])

    def alone(self, th):
        """all else a rival can only wait for"""
        return th.alone or self.rare()

    def a_pin(self, r, th):
        out = f"pin {self.outs[self.root][0]}, {r.choice(['low', 'high', 'off'])}"
        return self.alone(th) and r.choice([out] * 4 + ["irq"])

    def a_memory(self, r, th):
        op, at = r.choice(["st", "ld"]), [f"my+{r.randint(0, 15)}", "my+z", f"my+z+{r.randint(0, 511)}"]
        if op == "ld" or self.alone(th):
            at += [f"{64 + self.root * 8 + r.randint(0, 7)}", f"z+{r.randint(0, 511)}"]
        return f"{op} {r.choice('xyz')}, [{r.choice(at)}]"

    def a_queue(self, r, th):
        n = len(self.queues[self.root])
        if not self.alone(th):
            return None
        if n and r.random() < 0.4 or self.rare():
            return f"pull {r.choice('xyzpq')}, {self.root}"
        return f"push {self.root}, {r.choice(['x', 'y', 'z', 't', 'now', 'stat'])}" if n < 16 or self.rare() else None

    def a_spawn(self, r, th):
        """a second thread on same wires, queue and shared words"""
        if self.endless(th) or not th.alone or len(self.threads) > 11:
            return None
        return f"spawn {self.ahead(12)}"

    def a_tape(self, r, th):
        if not self.alone(th):
            return None
        return r.choice([f"mark {r.choice(['ui0', 'ui0', 'ui0', 'uio0', 'uio4', 'net0'])}",
                         f"rewind {r.choice([1, 2, 4, 8, 8, 16, 128])}"])


def image(seed):
    """lines of each thread, and what its outside world does"""
    r = random.Random(f"loose {seed}")
    roots = r.randint(3, 6)
    delays = [r.randint(*r.choice([(1, 4), (4, 40), (4, 40), (40, 120)])) for _ in range(5)]
    ui, uio = r.getrandbits(4), r.getrandbits(8)
    waves = [(0, WIRE["ui4"], 1)]
    for w in fuzz.INPUTS:
        waves += [x for x in fuzz.wave(r, w, (uio | ui << 8) >> WIRE[w] & 1, delays) if x[0] < END - 200]
    m = Writer(r, roots, delays, r.choice([0, 0, 0, 0, 0, 0, 0, 1, 1, 2]))
    m.outside = m.lv = m.was = uio | (0x20 | ui) << 8 | 0xFFFF0000
    m.outside &= 0xFFFF
    m.lv = m.was = m.lv & ~(15 << 20)
    for i in range(roots):
        at = i * m.part
        for k, text in enumerate([
                "wire ck=ui4", "do 1 { rise: }", *[f"mov {v}, {r.getrandbits(16)}" for v in "xyz"],
                *[f"mov {v}, {r.choice(delays)}" for v in "pq"], f"mov h, a{at + 12}",
                f"wire in={r.choice(fuzz.INPUTS)} ck={r.choice(fuzz.INPUTS)} out={m.outs[i][0]}"]):
            m.note(at + k, text)
        m.start(at)
    m.wave((100 + k, w, v) for k, w, v in waves)
    m.run(100 + END)
    threads = []
    for i in range(roots):
        at, last = i * m.part, max(k for k in m.lines if k // m.part == i)
        last = min(last + 14, at + m.part - 1)
        threads.append([f"a{k}: {m.lines.get(k, '')}" for k in range(at, last + 1)] + [f"end{i}: halt"])
    return threads, (ui, uio, waves, asks(seed, roots, m.part))


def asks(seed, roots, part):
    """what a host asks for, as clock, kind, id, address and word"""
    r = random.Random(f"host {seed}")
    rows = []
    for k in sorted(r.sample(range(END - 100), r.choice([0, 15, 50, 150]))):
        kind = r.choices(*zip(*HOST.items()))[0]
        root, slot = r.randrange(roots), r.choice([r.randrange(14), r.randrange(6)])
        who = {"reg": slot, "push": root, "pull": root}.get(kind, 0)
        addr = {"reg": r.choice([0, 1, 2, 3, 4, 6, 6, 8, 11, 12, 12, 13, 14, 15]), "imem": r.randrange(1024),
                "poly": r.randrange(4)}.get(kind, r.choice(
                    [root * 4 + r.randrange(4), 64 + root * 8 + r.randrange(8), 256 + slot * 16 + r.randrange(16)]
                    + [512 + r.randrange(512)] * (kind == "dmem_rd")))        # a word of tape
        mask = r.choice([1 << slot, 1 << slot, r.getrandbits(14) & r.getrandbits(14), 0xFFFF])
        word = {"start": f"a{root * part + 2}", "stop": mask}.get(kind, r.getrandbits(16))
        rows.append((k, kind, who, addr, word))
    return rows


def case(seed, threads, world, only=None):
    """only names wires that change, all of these without it"""
    text = "\n".join("\n".join(t) for t in threads) + "\n"
    known = {x.split(":")[0] for t in threads for x in t}
    text += "\n".join(f"{x}:" for x in NAMES if x not in known) + "\nhalt\n"      # nobody goes there in a model
    prog = asm.assemble(text, f"loose {seed}")
    prog.code += [3 << 30] * (512 - len(prog.code))
    r = random.Random(f"memory {seed}")
    prog.data = {i: r.getrandbits(16) for i in range(512)}
    ui, uio, waves, asked = world
    waves = [x for x in waves if only is None or x[1] in only]
    asked = [(k, kind, who, addr, prog.labels[word] if kind == "start" else
              prog.code[addr >> 1] >> 16 * (addr & 1) & 0xFFFF if kind == "imem" else word)       # as it was
             for k, kind, who, addr, word in asked]
    return Case(prog, waves, starts=[prog.labels[t[0].split(":")[0]] for t in threads], ui=ui, uio=uio, end=END,
                mem=[(0, 512)], peek=True, asks=asked)


async def differ(b, c):
    """what a replay says, or None for a program without a defined result"""
    rtl = await on_rtl(b, c)
    m, off, count = replay(rtl, c, cover.Cover)
    count = Counter(count) + Counter(f"host {x[1]}" for x in rtl.asked)
    return None if m.clash else off, count


def sort(text):
    """what kind of difference this is"""
    words = text.replace("uio", "uo").split()
    return re.sub(r"\d+", "", " ".join(words[:1 + (words[0] == "tape")])) + (" stuck" if "could go on" in text else "")


async def shrink(b, seed, threads, world, off, seconds=60):
    """drops threads, then lines, then waves and requests, while such a difference stays"""
    began, kind = time.time(), sort(off[0])

    async def fails(threads, only=None, asked=world[3]):
        if time.time() - began > seconds:
            return False
        try:
            off = (await differ(b, case(seed, threads, (*world[:3], asked), only)))[0]
        except (asm.AsmError, TypeError):       # a line is missing that others need
            return False
        return bool(off) and sort(off[0]) == kind

    asked = world[3]
    if asked and await fails(threads, asked=[]):
        asked = []
    for t in threads:
        if await fails([t], asked=asked):
            threads = [t]
            break
    for size in 16, 4, 1:
        for i in range(0, len(asked), size):
            less = [x for k, x in enumerate(asked) if x and not i <= k < i + size]
            if len(less) < len([x for x in asked if x]) and await fails(threads, asked=less):
                asked = [x if not i <= k < i + size else None for k, x in enumerate(asked)]
        asked = [x for x in asked if x]
    for size in 32, 16, 8, 4, 2, 1:
        for k, i in [(k, i) for k, t in enumerate(threads) for i in range(1, len(t), size)]:
            t = threads[k]
            empty = [x.split(":")[0] + ":" for x in t[i:i + size]]
            less = [*threads[:k], t[:i] + empty + t[i + size:], *threads[k + 1:]]
            if empty != t[i:i + size] and await fails(less, asked=asked):
                threads = less
    only = {x[1] for x in world[2]}
    for w in sorted(only):
        if await fails(threads, only - {w}, asked):
            only -= {w}
    return threads, only, asked


def show(name, c, off):
    print(f"FUZZ {name} differs {len(off)} times, ui {c.ui:x} uio {c.uio:x}")
    for x in off[:6]:
        print(f"FUZZ    {x}")
    for w in sorted({x[1] for x in c.waves}):
        print(f"FUZZ    wire {w} toggles at {[k for k, x, _ in c.waves if x == w][:40]}")


async def one(b, seed):
    """whether a program differs, and a count"""
    threads, world = image(seed)
    c = case(seed, threads, world)
    off, count = await differ(b, c)
    if off:
        show(f"loose {seed}", c, off)
        less, only, asked = await shrink(b, seed, threads, world, off)
        c = case(seed, less, (*world[:3], asked), only)
        off = (await differ(b, c))[0] or off
        show(f"loose {seed} short", c, off)
        for x in asked:
            print(f"FUZZ    host {x}")
        for t in less:
            print("\n".join(f"FUZZ    {x}" for x in t if x.split(":", 1)[1].strip() or x == t[0]))
        at = re.search(r"(?: at |\()(-?\d+)", off[0])
        rows, tape = await steps(b, c)
        end = int(at[1]) + 8 if at else END
        near = [x for x in rows if x[0] <= end][-60:]
        # threads named above may have got stuck long before
        for t in {int(n) for x in off for n in re.findall(r"^(?:alive|solo|path|thread) (\d+)", x)}:
            near += [x for x in rows if x[1] == t and x not in near][-25:]
        for k, t, ago, text in sorted(near):
            print(f"FUZZ    {k} thread {t} ago {ago} {text}")
        for k, behind, levels, plays in [x for x in tape if x[0] <= end][-40:] if "tape" in str(off) else []:
            print(f"FUZZ    {k} tape {behind} levels {levels:04b}{' plays' * plays}")
    return off, count, len(threads)


async def many(b, profiles, tally, seconds, first):
    began, unclear = time.time(), 0
    seeds = [int(x) for x in fuzz_run.ONE.split()] if fuzz_run.ONE else itertools.count(
        first + fuzz_run.PART, fuzz_run.CORES)
    for seed in seeds:
        if time.time() - began > seconds or len(tally.wrong) == 5:
            break
        tally.images += 1
        try:
            off, count, threads = await one(b, seed)
        except Exception:
            print(f"FUZZ loose {seed} stopped")
            traceback.print_exc()
            off, count, threads = True, {}, 0
        if off is None:
            unclear += 1
            continue
        tally.runs += 1
        tally.threads += threads
        tally.clocks += END
        tally.count.update(count)
        if off:
            tally.wrong.append(seed)
    print(f"FUZZ {unclear} programs without a defined result")
    print("FUZZ requests served", {k: v for k, v in sorted(tally.count.items()) if k[:4] == "host"})
    print("FUZZ requests met", dict(b.near))


async def run(dut, **kw):
    await fuzz_run.run(dut, "loose", many=many, **kw)
