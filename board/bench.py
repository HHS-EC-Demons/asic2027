#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""loads our chip into an fpga board, runs physical checks, writes one raw log and prints one table"""

import argparse
import datetime
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

import checks
import line
import pi


class Log:
    """raw log, each line has seconds since its start and a name of its check"""

    def __init__(self, path):
        self.path, self.file, self.name = path, open(path, "w"), "start"
        self.start = time.time()

    def __call__(self, *words):
        print(f"{time.time() - self.start:9.3f} [{self.name}]", *words, file=self.file, flush=True)


def options():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", help="names of checks to run, commas between")
    p.add_argument("--list", action="store_true", help="show all checks with their rules and stop")
    p.add_argument("--port", help="serial device of a board, found by itself if left out")
    p.add_argument("--bit", help="bitstream to load, else one which came with this file")
    p.add_argument("--loaded", action="store_true", help="board holds our bitstream already")
    p.add_argument("--seed", type=int, help="number behind all random data, else from clock")
    p.add_argument("--log", help="name of raw log")
    p.add_argument("--model", nargs=2, metavar=("WORLD", "WIRES"),
                   help="simulation of a netlist instead of a board, WIRES is chicago or desk")
    return p.parse_args()


def info():
    """build.json beside our bitstream"""
    try:
        return json.loads(checks.asset("build.json"))
    except FileNotFoundError:
        return {}


def load(log, path):
    """bitstream into memory of an fpga, its flash stays as it was"""
    about = info()
    if path:
        with open(path, "rb") as f:
            data = f.read()
    else:
        data = checks.asset("arty.bit")
    digest = hashlib.sha256(data).hexdigest()
    log("bitstream", len(data), "bytes, sha256", digest)
    log("build", json.dumps(about))
    if not path and about.get("sha256") != digest:
        raise line.Lost("bitstream is damaged, take a new copy of this file")
    if not shutil.which("openFPGALoader"):
        raise line.Lost("openFPGALoader is missing, install it or load arty.bit yourself and add --loaded")
    with tempfile.NamedTemporaryFile(suffix=".bit") as f:
        f.write(data)
        f.flush()
        for first in ([], ["sudo", "-n"]):
            p = subprocess.run([*first, "openFPGALoader", "-b", checks.BOARDS[1]["load"], f.name],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            text = p.stdout.decode(errors="replace").replace("\r", "\n")
            log(*first, "openFPGALoader gave", p.returncode, *[repr(t) for t in text.splitlines()[-6:]])
            if p.returncode == 0:
                break
        else:
            raise line.Lost("openFPGALoader could not load this board, its last lines are in our log")
    time.sleep(1)


def connect(log, args):
    """a board or a simulation of one, and a Raspberry Pi if there is one"""
    if args.model:
        sys.path.insert(0, os.path.join(checks.HERE, "sim"))
        import model
        with open(os.path.join(os.path.dirname(args.model[0]) or ".", "pads.h")) as f:
            first = next(int(t.split()[-1][:-1]) for t in f if " P_pmod " in t)
        world = model.World(args.model[0], getattr(model, args.model[1])(first))
        return model.Port(world), model.Pi(world) if args.model[1] == "chicago" else None
    here = pi.found()
    if here:
        here.free()         # no wire may be driven from two sides while a board loads
    if not args.loaded:
        load(log, args.bit)
    path = args.port or next(iter(line.ports()), None)
    if not path:
        raise line.Lost("no serial device found, plug a board in or name one with --port")
    log("serial device", path)
    return line.Port(path), here


def table(rows):
    wide = [max(len(r[i]) for r in rows) for i in range(2)]
    return "\n".join("  ".join([r[0].ljust(wide[0]), r[1].ljust(wide[1]), r[2]]).rstrip() for r in rows)


def main():
    args = options()
    if args.list:
        print(table([("check", "needs", "rule")] + [
            (name, "Raspberry Pi" if with_pi else "", rule) for name, rule, with_pi, _, _ in checks.CHECKS]))
        return 0
    only = args.only and [n.strip() for n in args.only.split(",")]
    unknown = [n for n in only or [] if n not in [c[0] for c in checks.CHECKS]]
    if unknown:
        sys.exit(f"no check has name {unknown[0]}, look at --list")
    now = datetime.datetime.now(datetime.timezone.utc)
    log = Log(args.log or f"bench_{now:%Y%m%d_%H%M%S}.log")
    kind = "SIMULATION of a netlist, no hardware" if args.model else "HARDWARE"
    if "pts" in (args.port or ""):
        kind = "TEST of this script, no hardware"
    log(kind, now.isoformat(timespec="seconds"))
    log("python", platform.python_version(), platform.system(), platform.release(), platform.machine())
    for name in ("bench.py", "checks.py", "line.py", "pi.py"):
        code = checks.asset("__main__.py" if name == "bench.py" and os.path.isfile(checks.HERE) else name)
        log("script", name, "sha256", hashlib.sha256(code).hexdigest())
    seed = args.seed if args.seed is not None else int(time.time())
    log("seed", seed)
    rows, here = [], None
    try:
        port, here = connect(log, args)
        if here and here.real:
            log(here.name, "called", platform.node())
            here.enable()
        bench = line.Bench(port).hello()
        run = checks.Run(bench, here, random.Random(seed), log)
        run.commit = os.environ.get("COMMIT") or info().get("commit")
        log("board", run.board["name"], "raspberry pi", here.name if here else "none")
        print(f"{kind}, {run.board['name']}, {here.name if here else 'no Raspberry Pi'}", flush=True)
        for name, rule, with_pi, real, check in checks.CHECKS:
            if only and name not in only and name not in ("who", "wires"):
                continue
            log.name = name
            log("rule", rule)
            begin = time.time()
            try:
                if with_pi and not here:
                    raise checks.Skip("no Raspberry Pi")
                if real and args.model:
                    raise checks.Skip("needs a real Raspberry Pi")
                run.rnd = random.Random(f"{seed} {name}")
                got = "passed", check(run)
            except checks.Skip as e:
                got = "skipped", str(e)
            except checks.Fail as e:
                got = "failed", str(e)
            except Exception as e:
                log(traceback.format_exc())
                got = "failed", f"{type(e).__name__}, {e}"
            log("result", *got)
            rows.append((name, *got))
            print(table([(name.ljust(12), got[0].ljust(7), f"{got[1]}, {time.time() - begin:.0f} s")]), flush=True)
            if got[0] == "failed":
                bench.hello()       # stops this run if our bridge is gone
        if args.model:
            log("wires fought, longest clocks, where, bad serial bytes", port.world.do("faults"))
        run.fresh()
        port.close()
    except (line.Lost, OSError) as e:
        log("stopped", traceback.format_exc())
        rows.append(("run", "failed", f"stopped, {e}"))
    finally:
        if here:
            here.free()
            if here.real:
                here.back()
    count = {k: sum(r[1] == k for r in rows) for k in ("passed", "failed", "skipped")}
    log.name = "end"
    for row in [("check", "result", "measured"), *rows]:
        log(*row)
    total = ", ".join(f"{n} {k}" for k, n in count.items())
    log(total)
    print(f"\n{table([('check', 'result', 'measured'), *rows])}\n\n{total}, raw log is {os.path.abspath(log.path)}")
    return int(count["failed"] > 0 or not count["passed"])


if __name__ == "__main__":
    sys.exit(main())
