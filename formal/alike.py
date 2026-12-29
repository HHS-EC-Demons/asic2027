#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""proves which changes of rtl make no difference, from any state and for any input, so no test can find these

python3 alike.py 3 20    # looks at part 3 of 20 of all changes test/mutants.py makes
"""

import contextlib
import io
import os
import pathlib
import random
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "test")]

import mutants  # noqa: E402
from equal import EVERY, levels, same, shared, source  # noqa: E402


MOST = 4 << 30      # bytes for one process, a change can turn a loop of rtl into one without an end


def ready(folder):
    """logic of rtl, with a name for each level it keeps and knowing which results may read a level nobody set"""
    net = source(folder)
    net.tie({f: (f, 0, f) for f in net.flops})
    net.doubt()
    return net


def tried(gold, twin):
    """results which differ in random states, where rtl as it is knows its level"""
    roll, wrong = random.Random(1), []
    for _ in range(4):
        inputs = {name: levels(roll) for name in shared(gold, twin)}
        a, b = gold.run(inputs, EVERY, *set(gold.sure.values())), twin.run(inputs, EVERY, *set(twin.sure.values()))
        for name, (net, _) in gold.want.items():
            far = twin.want[name][0]
            sure, clear = a[gold.sure[net]] if net in gold.sure else EVERY, b[twin.sure[far]] if far in twin.sure else EVERY
            if (a[name] ^ b[name] | ~clear) & sure:
                wrong.append(name)
        if wrong:
            break
    return wrong


def proved(gold, twin):
    """true once abc has a proof that both always agree"""
    one, other, kept = {}, {}, dict(gold.want)
    for name, (net, low) in kept.items():
        far, turned = twin.want[name]
        sure = [(f"s.{gold.sure[net]}", 0)] if net in gold.sure else []
        one[name], other[name] = [(f"s.{net}", low), *sure], [(f"g.{far}", turned), *sure]
        if far in twin.sure:
            one[f"sure.{name}"], other[f"sure.{name}"] = sure or [("s.1", 0)], [(f"g.{twin.sure[far]}", 0), *sure]
    for side in gold, twin:
        side.want = side.want | {f"known {net}": (net, 0) for net in side.sure.values()}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return same(shared(gold, twin), source=([("s.", gold)], one), twin=([("g.", twin), ("s.", gold)], other))
    finally:
        gold.want = kept


def verdict(gold, twin):
    if apart := gold.want.keys() ^ twin.want.keys():
        return f"{len(apart)} results only on one side, {min(apart)}"
    if other := [f for f in gold.flops if gold.flops[f].first != twin.flops[f].first]:
        return f"{len(other)} registers reset to another level, {other[0]}"
    if wrong := tried(gold, twin):
        return f"{len(wrong)} results differ, {wrong[0]}"
    return "alike" if proved(gold, twin) else "no proof"


def start():
    global gold
    resource.setrlimit(resource.RLIMIT_AS, (MOST, MOST))
    os.chdir(tempfile.mkdtemp())
    gold = ready(mutants.SRC)


def look(site):
    name, line, what, *_ = site
    began = time.time()
    shutil.rmtree("src", ignore_errors=True)
    mutants.planted(".", site)
    try:
        found = verdict(gold, ready("src"))
    except (SystemExit, subprocess.CalledProcessError) as e:
        found = f"stopped, {e}".splitlines()[0][:150]
    return f"ALIKE {name}.v:{line}\t{what}\t{found}\t{time.time() - began:.0f} s"


if __name__ == "__main__":
    part, parts = map(int, sys.argv[1:3])
    with ProcessPoolExecutor(os.cpu_count(), initializer=start) as pool:
        for row in pool.map(look, mutants.every()[part::parts]):
            print(row, flush=True)
