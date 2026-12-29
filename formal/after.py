#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves which changes of rtl make no difference in any run from reset on, where alike.py finds one from some state

python3 formal/after.py core.v:633 host.v:101       # looks at every change in these lines
python3 formal/after.py 3 10 quick.txt proof.txt    # part 3 of 10, of changes these lists say were missed

both rtl get one state, apart from registers which may differ, and abc looks for a run which shows a difference
"""

import functools
import os
import pathlib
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
from equal import source  # noqa: E402

LIMIT = 90          # seconds for one proof
TRIES = 24          # proofs, each with more registers which may differ


def tie(net, odd):
    """odd registers keep a level of their own, all others share it with rtl as it is"""
    net.tie({r: (f"twin.{r}" if r in odd else r, 0, r) for r in net.flops})
    if not net.sure:
        net.doubt()
    net.want |= {f"known {n}": (n, 0) for n in net.sure.values()}


def results(gold, twin, odd):
    """what has to agree on every clock, as nets of both sides and nets which are high while it counts"""
    for name, (net, _) in gold.want.items():
        ram, _, pin = name.partition(".A_")
        if name.startswith("known ") or name.endswith(".reset") or name[:-5] in odd and name.endswith(".next"):
            continue
        if pin.startswith("BIST_") and gold.want[f"{ram}.A_BIST_EN[0]"][0] == twin.want[f"{ram}.A_BIST_EN[0]"][0] == "0":
            continue                                    # tests of a memory are off for good
        far = twin.want[name][0]
        need = [gold.sure[net]] if net in gold.sure else []
        if pin and not pin.startswith("MEN"):           # a memory which is off hears nothing
            need.append(gold.want[f"{ram}.A_MEN[0]"][0])
        yield name, net, far, need, [twin.sure[far]] if far in twin.sure else []


def latch(put, after, name, first):
    """abc wants registers which start low, so one which starts high is kept turned, and one without a reset starts at any level"""
    high = 1 - (first or 0)
    put(f".names {after} {name}.in\n{high} 1\n.latch {name}.in {name}.out 0")
    if first is None:
        put(f".names begun unset.{name} {name}.out {name}.now\n1-1 1\n01- 1")
    else:
        put(f".names {name}.out {name}.now\n{high} 1")


def machine(f, gold, twin, odd):
    put = functools.partial(print, file=f)
    pins = {name for net in (gold, twin) for name, _ in net.free.values() if not name.endswith(".now")} - {"rst_n[0]"}
    put(".model after")
    for name in sorted(pins) + [f"unset.twin.{r}" for r in sorted(odd) if twin.flops[r].first is None]:
        put(".inputs", name)
    put(".outputs bad")
    put(".names rst_n[0]\n1\n.names one\n1\n.latch one begun 0")
    gold.write(f, "s.")
    twin.write(f, "g.")
    for r, at in gold.flops.items():
        latch(put, f"s.{at.next}", r, at.first)
    for r in sorted(odd):
        latch(put, f"g.{twin.flops[r].next}", f"twin.{r}", twin.flops[r].first)
    ends = []
    for name, net, far, need, sure in results(gold, twin, odd):
        ends.append(f"d.{len(ends)}")
        put(".names", f"s.{net}", f"g.{far}", *(f"s.{n}" for n in need), *(f"g.{n}" for n in sure), ends[-1])
        put("\n".join(both + "1" * len(need) + "-" * len(sure) + " 1" for both in ("10", "01")))
        if sure:
            put("--" + "1" * len(need) + "0 1")
    level = 0
    while len(ends) > 1:
        level += 1
        some = [ends[i:i + 8] for i in range(0, len(ends), 8)]
        for i, part in enumerate(some):
            put(".names", *part, f"o{level}.{i}")
            put("\n".join("-" * k + "1" + "-" * (len(part) - k - 1) + " 1" for k in range(len(part))))
        ends = [f"o{level}.{i}" for i in range(len(some))]
    put(f".names {ends[0]} bad\n1 1\n.end")


def levels(net, order, free):
    """level of every net on one clock"""
    now = {"0": 0, "1": 1, "x": 0}
    for n, (name, low) in net.free.items():
        now[n] = free.get(name, 0) ^ low
    for n in order:
        pins, table = net.made[n]
        now[n] = table >> sum(now[p] << i for i, p in enumerate(pins)) & 1
    return now


def play(gold, twin, odd, run):
    """plays a run abc found until results differ, and returns a clock and these results"""
    state = {f"{r}.now": at.first for r, at in gold.flops.items()}
    for r in odd:
        first = twin.flops[r].first
        state[f"twin.{r}.now"] = run.get((f"unset.twin.{r}", 0), 0) if first is None else first
    orders = gold.order(), twin.order()
    for clock in range(1 + max(k for _, k in run)):
        free = state | {name: v for (name, k), v in run.items() if k == clock} | {"rst_n[0]": 1}
        a, b = levels(gold, orders[0], free), levels(twin, orders[1], free)
        apart = [name for name, net, far, need, sure in results(gold, twin, odd)
                 if all(a[n] for n in need) and (a[net] != b[far] or not all(b[n] for n in sure))]
        if apart:
            return clock, apart
        state = {f"{r}.now": a[at.next] for r, at in gold.flops.items()} | {f"twin.{r}.now": b[twin.flops[r].next] for r in odd}
    return None, []


def verdict(gold, twin, say=lambda *a, **k: None):
    if apart := gold.flops.keys() ^ twin.flops.keys():
        return f"{len(apart)} registers only on one side, {min(apart)}"
    odd, began = {r for r in gold.flops if gold.flops[r].first != twin.flops[r].first}, time.time()
    for n in range(TRIES):
        tie(gold, ())
        tie(twin, odd)
        if gone := {k for k in gold.want.keys() ^ twin.want.keys() if not k.startswith("known ")}:
            return f"{len(gone)} results only on one side, {min(gone)}"
        with open("after.blif", "w") as f:
            machine(f, gold, twin, odd)
        pathlib.Path("after.cex").unlink(missing_ok=True)
        script = f"read_blif after.blif; strash; ifraig; print_stats; pdr -T {LIMIT}; write_cex -n after.cex"
        out = subprocess.run(["yosys-abc", "-c", script], capture_output=True, text=True).stdout
        say(f"proof {n + 1}, {len(odd)} registers may differ", *out.splitlines()[-6:], sep="\n  ")
        if "proved" in out.lower():
            return "alike after reset"
        if not os.path.exists("after.cex"):
            return "no proof after reset"
        text = pathlib.Path("after.cex").read_text()
        run = {(name, int(k)): int(v) for name, k, v in re.findall(r"(\S+)@(\d+)=([01])", text)}
        if not run:
            return f"no run in {text[:60]!r}"
        clock, apart = play(gold, twin, odd, run)
        say(f"  a run of {1 + max(k for _, k in run)} clocks, clock {clock} differs in", *apart[:12])
        if not apart:
            return "no proof after reset, a run shows nothing"
        if shown := [name for name in apart if not name.endswith(".next")]:
            return f"differs {clock} clocks after reset, {shown[0]}"
        odd |= {name[:-5] for name in apart}
        if time.time() - began > 5 * LIMIT:
            break
    return f"no proof after reset, {len(odd)} registers may differ"


def look(site, say=lambda *a, **k: None):
    name, line, what, *_ = site
    began, home = time.time(), os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            gold = source(mutants.SRC, loose=True)
            mutants.planted(".", site)
            found = verdict(gold, source("src", loose=True), say)
        except (SystemExit, subprocess.CalledProcessError) as e:
            found = f"stopped, {e}".splitlines()[0][:150]
        finally:
            os.chdir(home)
    return f"AFTER {name}.v:{line}\t{what}\t{found}\t{time.time() - began:.0f} s"


if __name__ == "__main__":
    todo = mutants.every()[1:]
    if ":" in sys.argv[1]:
        todo = [s for s in todo if f"{s[0]}.v:{s[1]}" in sys.argv[1:]]
    else:
        how = mutants.ends(sys.argv[3:])
        todo = [s for s in todo if how.get((f"{s[0]}.v:{s[1]}", s[2])) == "missed"][int(sys.argv[1])::int(sys.argv[2])]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for row in pool.map(look, todo, [functools.partial(print, flush=True)] * len(todo)):
            print(row, flush=True)
