#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves that a change of rtl only reaches registers while nobody can read them

many registers keep an old level after its last use. below, each of these has a condition, made from other
registers, for when its level matters. then two chips, one of them changed, start from any two states which
agree wherever levels matter. if all outputs agree, and both states agree again wherever levels matter next,
nobody can ever tell these chips apart
"""

import collections
import contextlib
import functools
import io
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "test")]

import mutants  # noqa: E402
from equal import EVERY, TRIES, group, levels, same, source  # noqa: E402
from logic import Flop  # noqa: E402

SETTLE = 4  # clocks after reset until registers with another first level must agree
STUFF = 9, 10, 11   # bits of a mode, 0 if it stuffs nothing
PAIRS = 0, 8, 2, 3, 4, 5, 7, 9     # register which gets each pair a copy is sent
BEGUN = "begun"     # a register only our proof has, high once a thread has run after a reset
READS = 3, 5, 8, 9  # host commands which read


class When:
    """conditions as logic on registers, on their levels now or on next ones"""

    def __init__(self, net, end):
        self.net, self.end = net, end
        self.home = {name: flop for flop, at in net.flops.items() for name in net.names[at.q]}

    def bit(self, name):
        return getattr(self.net.flops[self.home[name]], self.end)

    def both(self, *nets):
        return functools.reduce(lambda a, b: self.net.add([a, b], 0b1000), nets)

    def some(self, *nets):
        return functools.reduce(lambda a, b: self.net.add([a, b], 0b1110), nets)

    def off(self, net):
        return self.net.add([net], 0b01)

    def among(self, name, size, values, low=0):
        """some bits of a register hold one of these numbers"""
        return self.net.add([self.bit(f"{name}[{low + i}]") for i in range(size)], sum(1 << v for v in set(values)))


def matters(w, slots):
    """start of a register's name to a condition for its level to matter, all others always do"""
    b, both, some, off, among = w.bit, w.both, w.some, w.off, w.among
    core, host, tape = "u_core.", "u_host.", "u_core.u_tape."
    d_v, d_host, d_copy = (b(core + n) for n in ("d_v", "d_host", "d_copy"))
    x_v, x_host, x_copy = (b(core + n) for n in ("x_v", "x_host", "x_copy"))
    m_v, m_yv, m_mem, m_host, m_copy = (b(core + n) for n in ("m_v", "m_yv", "m_mem", "m_host", "m_copy"))
    sending = among(core + "cp", 3, range(1, 8))
    out = {}
    for g in range(slots):
        t = f"{core}slot[{g}].t."
        live = some(b(t + "alive"), b(t + "fill"))
        # a parent's registers still travel to its copies after its end
        here = some(live, both(sending, among(core + "from_tid", 4, [g])), both(d_copy, among(core + "d_tid", 4, [g])))
        for name in ("pins", "guard", "ls", "lb", "dv", "wv", "doe", "cv", "coe", "dd", "cd", *(f"mode[{i}]" for i in range(13))):
            out[t + name] = here
        out[t + "rc"] = both(here, some(*(b(f"{t}mode[{i}]") for i in STUFF)))
        for name in "rf", "w", "woke", "seen":
            out[t + name] = live
        out[t + "wch[0]"] = both(live, among(t + "w", 3, [4, 5, 6]))
        out[t + "wch[1]"] = out[t + "wch[2]"] = both(live, among(t + "w", 3, [5, 6]))
        for name in "ph", "first", "sk", "n", "rem", "ea", "eb", "dr", "ckd", "ind", "swap":
            out[t + name] = b(t + "run")
        # a blocked pull goes on once if its stream has failed
        out[t + "str"] = some(b(t + "run"), both(live, b(t + "rf")))
    of_thread = both(x_v, off(x_host))
    for name in "d_host", "d_tid":
        out[core + name] = d_v
    out[core + "d_hreg"] = both(d_v, d_host)
    out[core + "d_pc"] = both(d_v, off(d_copy))
    for name in "x_host", "x_tid", "x_b", *(f"x_insn[{i}]" for i in range(25, 32)):
        out[core + name] = x_v
    # a read for a host or a copy goes past most of an instruction, and only three pairs of registers use both halves
    copied = both(x_v, x_copy)
    for i in range(25):
        out[f"{core}x_insn[{i}]"] = of_thread if 3 <= i < 21 else some(of_thread, copied)
    out[core + "x_insn[26]"] = both(x_v, some(off(x_host), x_copy))     # a host's or with 0 could be an xor
    halves = among(core + "x_insn", 3, [1, 2]), among(core + "x_insn", 3, [7])
    count = some(*(b(f"{core}x_b[{i}]") for i in STUFF))        # of ones, goes with a mode which stuffs
    for i in range(16):
        out[f"{core}x_a[{i}]"] = some(both(x_v, off(x_copy)), both(copied, some(halves[0], both(halves[1], count) if i < 3 else halves[1])))
    for name in "x_io", "x_iok", "x_pc", "x_cx", "x_cy":
        out[core + name] = of_thread
    out[core + "m_mem"] = out[core + "m_dst"] = m_v
    out[core + "m_over"] = both(m_v, off(m_copy))
    out[core + "m_tid"] = both(some(m_v, m_yv), off(m_copy))
    out[core + "m_res"] = some(both(m_v, off(m_mem)), m_host)
    halves = among(core + "m_dst", 4, [8]), among(core + "m_dst", 4, [9])
    count = some(*(b(f"{core}m_res[{i}]") for i in STUFF))
    for i in range(16):
        out[f"{core}m_y[{i}]"] = some(m_yv, both(m_copy, some(halves[0], both(halves[1], count) if i < 3 else halves[1])))
    out[core + "turn"] = sending
    # a copy's count gets back 3 clocks it missed, if time passed then
    x_time = both(x_copy, among(core + "x_insn", 4, [8], 21))
    m_time = both(m_copy, among(core + "m_dst", 4, [8]))
    lag = [b(f"{core}lag[{i}]") for i in range(3)]
    out[core + "steps[0]"] = some(x_time, m_time, lag[0])
    out[core + "steps[1]"] = some(m_time, lag[0], lag[1])
    out[core + "steps[2]"] = some(*lag)
    # held up forks take turns, going round from last parent, so from_tid always matters
    out[core + "lead"] = b(core + "lead_v")
    out[core + "last_tid"] = b(BEGUN)
    out[core + "from_spawn"] = some(sending, d_copy)
    out[core + "q_at"] = some(b(core + "q_in"), b(core + "q_out"))
    out[core + "took"] = some(b("h_start"), of_thread)
    out["h_rdata"] = b("h_done")
    out["h_valid"] = some(b("h_done"), b(core + "h_mrd"), b(core + "h_trd"))
    # tape
    out[tape + "lv"] = b(tape + "on")
    out[tape + "turns"] = b(tape + "on")
    out[tape + "first"] = both(b(tape + "on"), b(tape + "turns"))
    for name in "mptr", "moff", "mlv", "mlw":
        out[tape + name] = b(tape + "marked")
    away = off(b(tape + "live"))
    for name in "rd", "off", "ev", "get":
        out[tape + name] = away
    out[tape + "e"] = both(away, b(tape + "ev"))
    for i in (*range(14), *range(16, 20)):
        out[f"u_core.u_wires.val[{i}]"] = b(f"u_core.u_wires.oe[{i}]")
    # host port
    chosen = off(b(host + "cs_s[1]"))
    asks = {n: b("h_" + n) for n in ("imem", "dmem_rd", "dmem_wr", "push", "pull", "start", "stop", "reg", "poly")}
    known = both(chosen, among(host + "ph", 2, [1, 2, 3]))
    out[host + "ph"] = out[host + "cnt"] = chosen
    out[host + "cmd"] = known
    for i in range(16):
        out[f"{host}sh[{i}]"] = both(chosen, among(host + "cnt", 5, range(i + 1, 32))) if i < 15 else "0"
    out[host + "good"] = both(chosen, among(host + "ph", 2, [2, 3]), among(host + "cnt", 5, range(1, 32)), among(host + "cmd", 4, READS))
    out["h_id"] = out["h_addr"] = some(known, *asks.values())
    out["h_wdata"] = some(*(asks[n] for n in ("imem", "dmem_wr", "push", "start", "stop", "poly")))
    return out


def usual(w, slots):
    """what always holds from reset on, and lets conditions above stay simple"""
    b, both, some, off, among = w.bit, w.both, w.some, w.off, w.among
    c = "u_core."
    needs = lambda a, *more: some(off(a), both(*more))  # noqa: E731
    x_copy, x_read = b(c + "x_copy"), both(b(c + "x_v"), b(c + "x_host"), off(b(c + "x_copy")))
    d_live = "0"
    out = [b("rst_s[0]"), b("rst_s[1]"),
           needs(b(c + "d_copy"), b(c + "d_v"), b(c + "d_host")), needs(x_copy, b(c + "x_v"), b(c + "x_host")),
           needs(b(c + "m_copy"), b(c + "m_v"), off(b(c + "m_mem"))), needs(b(c + "m_yv"), b(c + "m_v")),
           # a copy goes down as a mov, and a read for a host as an or with 0
           needs(x_copy, among(c + "x_insn", 6, [0b010000], 26)), needs(x_read, among(c + "x_insn", 6, [0b010100], 26))]
    for name in "last_tid", "d_tid", "x_tid", "m_tid", "from_tid":
        out.append(among(c + name, 4, range(slots)))
    out.append(needs(x_read, *(off(b(f"{c}x_b[{i}]")) for i in range(16))))
    for pair, dst in (1, 8), (7, 9):
        ends = among(c + "x_insn", 3, [pair]), among(c + "x_insn", 4, [dst], 21)
        out.append(needs(x_copy, some(both(*ends), off(some(*ends)))))
    out.append(some(b(c + "u_tape.on"), both(b(c + "u_tape.live"), off(b(c + "u_tape.marked")))))
    out += before(w, slots)
    for g in range(slots):
        t = f"{c}slot[{g}].t."
        alive, fill, run = b(t + "alive"), b(t + "fill"), b(t + "run")
        out += [among(t + "root", 4, range(slots)), needs(run, alive), needs(fill, off(alive), among(t + "w", 3, [0]), among(t + "hs", 2, [0, 1])),
                needs(both(fill, b(c + "m_v"), among(c + "m_tid", 4, [g])), b(c + "m_copy"))]
        d_live = some(d_live, both(alive, among(c + "d_tid", 4, [g])))
    out.append(some(off(b(c + "d_v")), b(c + "d_host"), d_live))
    return both(*out)


def before(w, slots):
    """until a first thread runs, a host starts one at most, which runs on its very next clock"""
    b, both, some, off, among = w.bit, w.both, w.some, w.off, w.among
    c, host = "u_core.", "u_host."
    alive = [b(f"{c}slot[{g}].t.alive") for g in range(slots)]
    any_alive, start = some(*alive), b("h_start")
    room = some(*(b(f"{c}spare[{i}]") for i in range(1, 5)))
    quiet = [off(b(c + n)) for n in ("busy", "h_waits", "cp[0]", "cp[1]", "cp[2]")]
    quiet += [some(off(b(f"{c}{s}_v")), b(f"{c}{s}_host")) for s in "dx"]
    quiet += [off(both(alive[g], alive[k])) for g in range(slots) for k in range(g)]
    for g in range(slots):
        t = f"{c}slot[{g}].t."
        quiet += [off(b(t + "fill")), off(b(t + "run")), among(t + "w", 3, [0])]
    asks, later = [off(b(n)) for n in ("h_imem", "h_reg", "h_stop")], b(host + "sck_s[2]")     # a bit came one clock ago
    quiet += [some(off(any_alive), both(off(start), off(b(c + "d_v")), off(b(c + "x_v")), *asks)), some(off(b(c + "took")), any_alive),
              some(off(start), both(room, later, off(any_alive), off(b(c + "d_v")), *asks)), some(off(b("h_reg")), later),
              some(room, both(off(start), among(host + "ph", 2, [0])))]
    return [some(b(BEGUN), both(*quiet))]


def counted(w, slots):
    """threads in all slots but one have a root less than there are roots, so while a slot is free a root is free too"""
    core = "u_core.slot[{}].t."
    live = [w.some(w.bit(core.format(g) + "alive"), w.bit(core.format(g) + "fill")) for g in range(slots)]
    used = [w.some(*(w.both(live[g], w.among(core.format(g) + "root", 4, [r])) for g in range(slots))) for r in range(slots)]
    return w.some(w.both(*live), w.off(w.both(*used)))


def spread(net, conditions):
    """a condition for each flip-flop which has one"""
    out = {}
    for flop, at in net.flops.items():
        for name in net.names[at.q]:
            for start in name, re.sub(r"\[\d+\]$", "", name):
                if start in conditions:
                    out[flop] = conditions[start]
    left = {start for start in conditions if not any(re.sub(r"\[\d+\]$", "", n) == start or n == start for at in net.flops.values() for n in net.names[at.q])}
    if left - {"u_host.sh[15]"}:
        raise SystemExit(f"FAIL no register named {', '.join(sorted(left)[:9])}")
    return out


class Rules:
    """a chip with conditions for its registers, outputs and memory pins"""

    def __init__(self, net):
        self.net = net
        self.slots = slots = int(re.search(r"SLOTS = (\d+)", pathlib.Path(mutants.SRC, "top.v").read_text())[1])
        now, after = When(net, "q"), When(net, "next")
        self.home = now.home
        self.up = {self.home[f"rst_s[{i}]"] for i in range(2)}      # high once reset has ended
        self.tell = False       # whether to print what a wrong result reads
        self.now = spread(net, matters(now, slots))
        self.after = {f"{flop}.next": cond for flop, cond in spread(net, matters(after, slots)).items()}
        self.usual, self.stays = usual(now, slots), usual(after, slots)
        # a changed chip may hold other levels here while these do not matter
        self.own, agree = {}, []
        for name in (*(f"u_core.last_tid[{i}]" for i in range(4)), "u_core.x_insn[26]"):
            flop = self.home[name]
            self.own[flop] = f"twin.{flop}.now"
            its = net.last = net.last + 1
            net.free[its] = self.own[flop], 0
            agree.append(now.some(now.off(self.now[flop]), net.add([net.flops[flop].q, its], 0b1001)))
        self.true = now.both(self.usual, counted(now, slots), *agree)
        for name in net.outs:
            ram, _, pin = name.partition(".A_")
            if found := re.fullmatch(r"uio_out\[(\d)\]", name):
                self.after[name] = net.outs[f"uio_oe[{found[1]}]"]
            elif pin.startswith("BIST_") and not pin.startswith("BIST_EN"):
                self.after[name] = net.outs[f"{ram}.A_BIST_EN[0]"]
            elif pin and not pin.startswith(("MEN", "DLY", "BIST")):
                on = net.outs[f"{ram}.A_MEN[0]"]
                self.after[name] = now.both(on, net.outs[f"{ram}.A_WEN[0]"]) if pin.startswith(("DIN", "BM")) else on

    def when(self, name):
        """conditions for a result to matter, as nets of this chip"""
        return [(f"s.{self.true}", 0), (f"s.{self.after.get(name, '1')}", 0)]

    def conditions(self):
        return {n for n in (self.true, *self.now.values(), *self.after.values()) if n not in ("0", "1")}

    def first(self):
        """levels of all registers after reset"""
        return {name: 0 for name in names(self.net)} | {
            f"{f}.now": EVERY * (at.first or f in self.up) for f, at in self.net.flops.items()}

    def tries(self, roll):
        """random levels in which most of what always holds does"""
        out = {name: levels(roll) for name in names(self.net)}
        at = lambda name: f"{self.home[name]}.now"  # noqa: E731
        c = "u_core."
        for flop in self.up:
            out[f"{flop}.now"] = EVERY
        for name in [c + n for n in ("last_tid", "d_tid", "x_tid", "m_tid", "from_tid")] + [f"{c}slot[{g}].t.root" for g in range(self.slots)]:
            numbers = [roll.randrange(self.slots) for _ in range(TRIES)]
            for i in range(4):
                out[at(f"{name}[{i}]")] = sum((n >> i & 1) << k for k, n in enumerate(numbers))
        for g in range(self.slots):
            alive, fill, run, *none = (at(f"{c}slot[{g}].t.{n}") for n in ("alive", "fill", "run", "w[0]", "w[1]", "w[2]", "hs[1]"))
            out[fill] &= ~out[alive]
            out[run] &= out[alive]
            for n in none:
                out[n] &= ~out[fill]
        out[at(BEGUN)] = EVERY
        on, live, marked = (at(f"{c}u_tape.{n}") for n in ("on", "live", "marked"))
        out[live] |= EVERY & ~out[on]
        out[marked] &= out[on]
        d_v, d_host, d_copy, x_v, x_host, x_copy, m_v, m_copy = (
            at(c + n) for n in ("d_v", "d_host", "d_copy", "x_v", "x_host", "x_copy", "m_v", "m_copy"))
        out[d_v] |= out[d_copy]
        out[d_host] |= out[d_copy]
        out[x_v] |= out[x_copy]
        out[x_host] |= out[x_copy]
        out[m_v] |= out[m_copy] | out[at(c + "m_yv")]
        out[at(c + "m_mem")] &= ~out[m_copy]
        for i, level in enumerate((0, 0, ~out[x_copy], 0, EVERY, 0)):
            bit = at(f"{c}x_insn[{26 + i}]")
            out[bit] = out[bit] & ~out[x_host] | out[x_host] & level
        for i in range(16):
            out[at(f"{c}x_b[{i}]")] &= ~out[x_host] | out[x_copy]
        pair = [out[at(f"{c}x_insn[{i}]")] for i in range(3)]
        is_pair = [functools.reduce(int.__and__, (v if n >> i & 1 else EVERY & ~v for i, v in enumerate(pair))) for n in range(8)]
        for i in range(4):
            bit = at(f"{c}x_insn[{21 + i}]")
            goes = sum(is_pair[n] for n, dst in enumerate(PAIRS) if dst >> i & 1)
            out[bit] = out[bit] & ~out[x_copy] | goes & out[x_copy]
        return out | {name: out[f"{flop}.now"] for flop, name in self.own.items()}


def shapes(net, seen):
    """a number for each net, equal for nets made alike from equal inputs"""
    out = {n: seen.setdefault(n, len(seen)) for n in "01x"} | {n: seen.setdefault(at, len(seen)) for n, at in net.free.items()}
    for n in net.order():
        pins, table = net.made[n]
        out[n] = seen.setdefault((table, *(out[p] for p in pins)), len(seen))
    return out


def others(rules, twin):
    """results whose logic is not built alike on both sides, and registers with another reset"""
    seen, gold = {}, rules.net
    a, b = shapes(gold, seen), shapes(twin, seen)
    apart = [n for n in gold.want if n in twin.want and a[gold.want[n][0]] != b[twin.want[n][0]]]
    return ([n for n in apart if not n.endswith(".reset")],
            [n for n in apart if n.endswith(".reset") and twin.flops[n[:-6]].first is not None])


def names(*nets):
    return sorted({name for net in nets for name, _ in net.free.values() if not name.startswith("s.")})


def unsettled(rules, twin, todo):
    """from states which agree where levels matter, both have to give equal results where these matter, and none
    from a level which does not, returns what does not"""
    gold, kept, had, doubts = rules.net, rules.net.want, (twin.want, dict(twin.free)), {}
    for flop, cond in rules.now.items():
        if flop in rules.own:
            twin.free[twin.flops[flop].q] = rules.own[flop], 0
        elif flop in twin.flops:
            twin.last += 1
            twin.free[twin.last] = f"s.{cond}", 0
            doubts[twin.flops[flop].q] = twin.last
    twin.want = {n: twin.want[n] for n in todo}
    twin.doubt(doubts)
    gold.want = {n: gold.want[n] for n in todo}
    roll, found = random.Random(1), {}
    try:
        if wrong := tried(rules, twin, todo, [rules.tries(roll) for _ in range(4)]):
            return wrong
        if proved(rules, twin, todo, found):
            return []
        return found and tried(rules, twin, todo, [found, dict(zip(found, reversed(found.values())))], 1) or ["no proof"]
    finally:
        gold.want, (twin.want, twin.free) = kept, had


def tried(rules, twin, todo, states, every=EVERY):
    """results which differ in some of these states"""
    for inputs in states:
        a = rules.net.run(inputs, every, *rules.conditions()) | {"0": 0, "1": every}

        def differs(names, held=()):
            """wrong ones of these results, while all levels with these conditions matter"""
            b = twin.run(inputs | {f"s.{n}": every if n in held else v for n, v in a.items()}, every, *set(twin.sure.values())) | {"0": 0}
            clear = {n: b[twin.sure[far]] if far in twin.sure else every for n in names for far in [twin.want[n][0]]}
            return [n for n in names if (a[n] ^ b[n] | ~clear[n]) & a[rules.true] & a[rules.after.get(n, "1")]]

        if wrong := differs(todo):
            if rules.tell:
                blame(rules, wrong, differs)
                if every == 1:
                    show(rules, inputs)
            return wrong
    return []


def show(rules, inputs):
    """registers of one state which are not 0, a line for each part of our chip"""
    parts = collections.defaultdict(lambda: collections.defaultdict(int))
    for flop, at in rules.net.flops.items():
        name = min(rules.net.names[at.q], key=lambda n: ("slot[" not in n, len(n)))
        part, reg, i = re.fullmatch(r"(.*?\.)?([^.]*?)(?:\[(\d+)\])?", name).groups()
        parts[part or "top"][reg] |= inputs[f"{flop}.now"] << int(i or 0)
    for part, regs in parts.items():
        print("  ", part, *(f"{reg}={v:x}" for reg, v in regs.items() if v), flush=True)


def blame(rules, wrong, differs):
    """prints which registers each kind of wrong result reads, found by halves"""
    seen = set()
    for n in wrong:
        if (kind := re.sub(r"\d+", "#", n)) in seen:
            continue
        seen.add(kind)
        every = left = sorted(set(rules.now.values()))
        if differs([n], every):
            print("  ", n, "differs by a level both chips may hold apart", flush=True)
            continue
        while len(left) > 1:
            half = left[:len(left) // 2], left[len(left) // 2:]
            smaller = [h for h in half if differs([n], set(every) - set(h))]
            if not smaller:
                break
            left = smaller[0]
        of = {re.sub(r"\[\d+\]$", "", min(rules.net.names[rules.net.flops[f].q], key=len)) for f, c in rules.now.items() if c in left}
        print("  ", min(rules.net.names[rules.net.flops[n[:-5]].q], key=len) if n.endswith(".next") else n,
              "reads one of", *sorted(of), flush=True)


def proved(rules, twin, todo, found):
    gold, one, other = rules.net, {}, {}
    for n in todo:
        (net, low), (far, turned), when = gold.want[n], twin.want[n], rules.when(n)
        one[n], other[n] = [(f"s.{net}", low), *when], [(f"g.{far}", turned), *when]
        if far in twin.sure:
            one[f"sure.{n}"], other[f"sure.{n}"] = when, [(f"g.{twin.sure[far]}", 0), *when]
    gold.want = gold.want | {f"when {n}": (n, 0) for n in rules.conditions()}
    twin.want = twin.want | {f"sure {n}": (n, 0) for n in twin.sure.values()}
    return same(names(gold, twin), found, source=([("s.", gold)], one), twin=([("g.", twin), ("s.", gold)], other))


def always(rules):
    """what always holds does so after reset, and on each clock if it did one before"""
    gold, kept = rules.net, rules.net.want
    if gold.run(rules.first(), EVERY, rules.usual)[rules.usual] != EVERY:
        raise SystemExit("FAIL a rule is wrong after reset")
    ends = gold.add([rules.usual, rules.stays], 0b1101)
    gold.want = {"ends": (ends, 0)}
    try:
        return same(names(gold), always=([("s.", gold)], {"ends": [(f"s.{ends}", 0)]}), true=([], {"ends": []}))
    finally:
        gold.want = kept


def narrow(rules):
    """registers which only ever hold one level in random states our rules allow, so a rule may ask for too much"""
    roll, some, seen = random.Random(2), 0, {f"{flop}.now": 0 for flop in rules.net.flops} | {name: 0 for name in rules.own.values()}
    for _ in range(4):
        inputs = rules.tries(roll)
        fine = rules.net.run(inputs, EVERY, rules.true)[rules.true]
        some += fine.bit_count()
        for name in seen:
            seen[name] |= bool(inputs[name] & fine) | bool(~inputs[name] & fine) << 1
    print(some, "of", 4 * TRIES, "random states follow our rules", flush=True)
    up = {f"{flop}.now" for flop in (*rules.up, rules.home[BEGUN])}
    return [name for name, levels in seen.items() if levels != 3 and name not in up]


def early(rules, twin):
    """registers which leave reset on another level, or on any, while it matters"""
    first = {f: at.first for f, at in rules.net.flops.items()}
    apart = [f for f, at in twin.flops.items() if at.first != first[f]]
    got = rules.net.run(rules.first(), EVERY, *rules.conditions()) | {"0": 0}
    return [f for f in apart if f not in rules.now or got[rules.now[f]]]


class Steps:
    """a chip on its first clocks after reset, as one piece of logic"""

    def __init__(self, net, loose, up):
        self.net, self.loose = net, loose
        self.after = {f"{flop}.now": at for flop, at in net.flops.items()}
        self.up = {f"{flop}.now" for flop in up}
        self.inputs = set()

    def write(self, f, mark):
        for step in range(SETTLE):
            here = f"{mark}{step}."
            print(f".names {here}0\n.names {here}x\n.names {here}1\n1", file=f)
            for n, (name, low) in self.net.free.items():
                at = self.after.get(name)
                if at and step and (at.next != "x" or not self.loose):
                    print(f".names {mark}{step - 1}.{at.next} {here}{n}\n1 1", file=f)
                elif at and (at.first is not None or name in self.up):
                    print(f".names {here}{n}" + "\n1" * (at.first or name in self.up), file=f)
                else:
                    print(f".names {self.input(name, step)} {here}{n}\n{1 - low} 1", file=f)
            for n in self.net.order():
                pins, table = self.net.made[n]
                # a level nobody set may read as anything, anew at each place
                ins = [self.input(f"open{n}.{i}", step) if p == "x" and self.loose else f"{here}{p}" for i, p in enumerate(pins)]
                print(".names", *ins, f"{here}{n}", file=f)
                for mix in range(1 << len(pins)):
                    if table >> mix & 1:
                        print("".join(str(mix >> i & 1) for i in range(len(pins))), "1", file=f)

    def input(self, name, step):
        self.inputs.add(f"{name}@{step}")
        return f"{name}@{step}"


def settles(rules, twin):
    """from reset on nobody can tell both chips apart, and a few clocks later they agree wherever levels matter"""
    gold, kept, one, other = rules.net, rules.net.want, {}, {}
    ends = [f"{flop}.next" for flop in twin.flops]
    gold.want = kept | {f"when {n}": (n, 0) for n in rules.conditions()}
    sides = Steps(gold, False, rules.up), Steps(twin, True, rules.up)
    for step in range(SETTLE):
        for n in (*gold.outs, *(ends if step == SETTLE - 1 else [])):
            when = [(f"s.{step}.{rules.after.get(n, '1')}", 0)]
            one[f"{n}@{step}"] = [(f"s.{step}.{gold.want[n][0]}", 0), *when]
            other[f"{n}@{step}"] = [(f"g.{step}.{twin.want[n][0]}", 0), *when]
    try:
        for side in sides:      # a first look only gathers names of inputs
            side.write(open(os.devnull, "w"), "")
        return same(sorted(sides[0].inputs | sides[1].inputs), source=([("s.", sides[0])], one), twin=([("g.", sides[1]), ("s.", sides[0])], other))
    finally:
        gold.want = kept


def verdict(rules, twin):
    gold = rules.net
    if more := twin.want.keys() - gold.want.keys():
        return f"{len(more)} results only here, {min(more)}"
    if lost := [n for n in gold.outs if n not in twin.want]:
        return f"{len(lost)} results lost, {lost[0]}"
    todo, resets = others(rules, twin)
    if resets:
        return f"{len(resets)} registers have another reset, {resets[0]}"
    if wrong := todo and unsettled(rules, twin, todo):
        return f"{len(wrong)} of {len(todo)} results differ, {wrong[0]}"
    late = early(rules, twin)
    if late and not settles(rules, twin):
        return f"{len(late)} registers leave reset on another level, {late[0]}"
    return "unused"


def start():
    global rules
    os.chdir(tempfile.mkdtemp())
    rules = Rules(ready(mutants.SRC))


def ready(folder):
    net = source(folder, True)
    runs = next(n for n, names in net.names.items() if "u_core.s_go" in names)
    q = net.last = net.last + 1
    net.names[q] = [BEGUN]
    alive = next(at for at in net.flops.values() if "u_core.slot[0].t.alive" in net.names[at.q])
    net.flops[BEGUN] = Flop(q, None, net.add([q, runs], 0b1110), alive.reset, 0)
    net.tie({f: (f, 0, f) for f in net.flops})
    return net


def look(site):
    name, line, what, *_ = site
    began = time.time()
    shutil.rmtree("src", ignore_errors=True)
    mutants.planted(".", site)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            found = verdict(rules, ready("src"))
    except subprocess.CalledProcessError:
        found = "no build"      # yosys takes no such rtl
    except SystemExit as e:
        found = f"stopped, {e}".splitlines()[0][:150]
    return f"UNUSED {name}.v:{line}\t{what}\t{found}\t{time.time() - began:.0f} s"


def main(part=0, parts=1):
    """both proofs about our rules themselves, or one part of these"""
    start()
    print(len(rules.now), "of", len(rules.net.flops), "registers only matter at times", flush=True)
    if not always(rules):
        sys.exit("FAIL a rule may stop to hold")
    print("PROVED rules on states hold from reset on", flush=True)
    if few := narrow(rules):
        sys.exit(f"FAIL {len(few)} registers hold one level only wherever our rules hold, {group(few)}")
    twin, rules.tell = ready(mutants.SRC), True
    todo = sorted(n for n in twin.want if not n.endswith(".reset"))
    todo = todo[len(todo) * part // parts:len(todo) * (part + 1) // parts]
    print(len(todo), "results from", todo[0], "to", todo[-1], flush=True)
    if wrong := unsettled(rules, twin, todo):
        sys.exit(f"FAIL {len(wrong)} results may read a level while its condition says no, {group(wrong)}")
    print("PROVED no result reads a register while its level does not matter", flush=True)


if __name__ == "__main__":
    todo = mutants.every()[1:]
    if lines := {w for w in sys.argv[1:] if ".v:" in w}:
        todo = [s for s in todo if f"{s[0]}.v:{s[1]}" in lines]
    elif len(sys.argv) < 4:
        sys.exit(main(*map(int, sys.argv[1:])))
    else:
        how = mutants.ends(sys.argv[3:])
        todo = [s for s in todo if how.get((f"{s[0]}.v:{s[1]}", s[2])) == "missed"][int(sys.argv[1])::int(sys.argv[2])]
    with ProcessPoolExecutor(os.cpu_count(), initializer=start) as pool:
        for row in pool.map(look, todo):
            print(row, flush=True)
