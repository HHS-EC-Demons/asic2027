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
import re
import shutil
import signal
import sys
import tempfile
import time
import traceback

import checks
import draw
import line
import look
import pair
import pi


class Log:
    """raw log, each line has seconds since its start and a name of its check"""

    def __init__(self, path):
        self.path, self.file, self.name = path, open(path, "w"), "start"
        self.start = time.time()

    def __call__(self, *words):
        print(f"{time.time() - self.start:9.3f} [{self.name}]", *words, file=self.file, flush=True)


def drawn(text):
    if not re.fullmatch("[0-9a-f]{64}", text) or text == pair.SEED:
        raise argparse.ArgumentTypeError("write all 64 hex digits of randomness, as drand shows for a later round than ours")
    return text


def options(names):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", help="names of checks to run, commas between")
    p.add_argument("--list", action="store_true", help="show all checks with their rules and stop")
    p.add_argument("--name", action="store_true", help="name whatever a person puts on first four pins, and show its bytes")
    p.add_argument("--find", action="store_true", help="find silent parts a person puts on first eight pins, 3.3 V only")
    p.add_argument("--look", action="store_true", help="tell if somebody else works on this computer and stop")
    p.add_argument("--share", action="store_true", help="run although others work on this Raspberry Pi, if all logins are yours")
    p.add_argument("--board", choices=names, help="needed only without a bitstream from pack.py")
    p.add_argument("--port", help="serial device of a board, found by itself if left out")
    p.add_argument("--bit", help="bitstream to load, else one which came with this file")
    p.add_argument("--loaded", action="store_true", help="board holds our bitstream already")
    p.add_argument("--seed", type=int, help="number behind all random data, else from clock")
    p.add_argument("--minutes", type=float, default=8, help="how long pair, learn, tight and both lottery checks may play, 8 if left out")
    p.add_argument("--numbers", help="protocols for pair, learn or tight, commas between, or 1/4 for a first of four parts, learn also takes 600-999, all if left out")
    p.add_argument("--draw", type=drawn, help="randomness of a later drand round, for 1,000 more protocols in pair or languages in learn which no simulation has played")
    p.add_argument("--log", help="name of raw log")
    p.add_argument("--model", nargs=2, metavar=("WORLD", "WIRES"),
                   help="simulation instead of a board, WIRES is chicago, adelaide, quiet or desk")
    return p.parse_args()


def info():
    """build.json beside our bitstream"""
    try:
        return json.loads(checks.asset("build.json"))
    except (FileNotFoundError, checks.Skip):
        return {}


LOAD = 400          # seconds a load may take, an acorn on a public bench took 93
SIGNALS = signal.SIGINT, signal.SIGTERM, signal.SIGHUP


class Ended(BaseException):
    """a signal ends this script, and no check may catch this"""


def end(number, _):
    raise Ended(signal.Signals(number).name)


def late(*_):
    raise checks.Fail("no end within its time limit")


# ---- a public bench has many visitors, and all share one login

def alone(log, args, here, past=True):
    """ends this run if somebody else works on this raspberry pi, or did so a short while ago"""
    if args.share or not here:
        return
    found = look.others(here.words, past)
    if found and not past:              # a short command in another window ends meanwhile
        time.sleep(look.AGAIN)
        found = look.others(here.words, past)
    log("look", "busy," if found else "free", *[short for short, _ in found])
    if found:
        print("\n".join(look.lines(found)), flush=True)
        raise line.Lost(f"{found[0][0]}, start again once nobody else works here, or add --share if all logins are yours")


class Guard:
    """a second process which gives all wires back even if this one is killed"""

    def __init__(self, here, bauds):
        out, self.into = os.pipe()
        self.child = os.fork()
        if self.child:
            os.close(out)
            return
        os.close(self.into)
        os.setsid()
        for s in (*SIGNALS, signal.SIGALRM):
            signal.signal(s, signal.SIG_IGN)
        text = b""
        while part := os.read(out, 4096):
            text += part
        *paths, last = text.decode().split("\n")
        if last != "done":
            for step in (*[lambda: line.Bench(line.Port(p)).hello(bauds).forget() for p in paths], here.free, here.back):
                try:
                    step()
                except Exception:       # a next step may still work
                    pass
        os._exit(0)

    def holds(self, path):
        """our bitstream answers on this serial device"""
        os.write(self.into, path.encode() + b"\n")

    def done(self):
        os.write(self.into, b"done")
        os.close(self.into)
        os.waitpid(self.child, 0)


# ---- bitstreams go into memory of an fpga, its flash stays as it was

def run(log, *words, limit=20):
    """a command with its last lines in our log, gives its code and its text"""
    code, out = look.tool(words, limit)
    text = out.decode(errors="replace").replace("\r", "\n")
    log("command", *words, "gave", code, *[repr(t) for t in text.splitlines()[-6:]])
    return code, text


def load_digilent(log, board, path):
    """arty and basys 3 over usb"""
    if not shutil.which("openFPGALoader"):
        raise line.Lost("openFPGALoader is missing, install it or load this board yourself and add --loaded")
    words = "openFPGALoader", "-b", board, path
    return run(log, *words, limit=LOAD)[0] == 0 or run(log, "sudo", "-n", *words, limit=LOAD)[0] == 0


def load_acorn(log, _, path):
    """an m.2 card beside a raspberry pi 5, in steps its public bench asks for"""
    with open(f"{look.PROC}/cmdline") as f:
        words = f.read().split()
    if any(w.startswith(("console=ttyAMA0", "console=serial0")) for w in words):
        raise line.Lost("kernel messages use serial line of this card, which could stop this computer, take another board")
    if run(log, "fuser", "-s", "/dev/ttyAMA0")[0] == 0:
        raise line.Lost("another visitor uses /dev/ttyAMA0, take another board")
    card = "/sys/bus/pci/devices/0001:01:00.0"
    if os.path.exists(card):
        with open(f"{card}/vendor") as f:
            vendor = f.read().strip()
        if vendor not in ("0x1e24", "0x10ee"):
            raise line.Lost(f"pcie address of this card belongs to {vendor}, take another board")
        run(log, "sudo", "-n", "sh", "-c", f"echo 1 > {card}/remove")
        if os.path.exists(card):
            raise line.Lost("card is still on its pcie bus, press reset and start again")
    chips = [t.split()[0] for t in run(log, "sudo", "-n", "gpiodetect")[1].splitlines() if "pinctrl-rp1" in t]
    if chips and os.path.realpath("/dev/gpiochip0") != f"/dev/{chips[0]}":
        run(log, "sudo", "-n", "ln", "-sfn", f"/dev/{chips[0]}", "/dev/gpiochip0")
    code, text = run(log, "openFPGALoader", "--cable", "libgpiod", "--pins", "10:9:11:8", path, limit=LOAD)
    for g in ("8", "9", "10", "11"):
        run(log, "sudo", "-n", "pinctrl", "set", g, "ip", "pd")
    return code == 0 and "done 1" in text


LOADERS = {"arty": load_digilent, "basys3": load_digilent, "acorn": load_acorn, "pair": load_acorn}


def load(log, board, path, ask):
    """our bitstream into this board, once ask() found nobody else"""
    if path:
        with open(path, "rb") as f:
            data = f.read()
    else:
        data = checks.asset("board.bit")
    digest = hashlib.sha256(data).hexdigest()
    log("bitstream", len(data), "bytes, sha256", digest)
    if not path and info().get("sha256") != digest:
        raise line.Lost("bitstream is damaged, take a new copy of this file")
    with tempfile.NamedTemporaryFile(prefix="bench", suffix=".bit") as f:
        f.write(data)
        f.flush()
        ask()
        begin = time.time()
        if not LOADERS[board](log, board, f.name):
            raise line.Lost("openFPGALoader could not load this board, its last lines are in our log")
    log("loaded in", round(time.time() - begin, 1), "s")
    time.sleep(1)


# ---- a board or a simulation of one, and a raspberry pi if there is one

def simulated(world, wires):
    sys.path.insert(0, os.path.join(checks.HERE, "sim"))
    import model
    with open(os.path.join(os.path.dirname(world) or ".", "pads.h")) as f:
        pads = {t.split()[3]: int(t.split()[5][:-1]) for t in f if " P_" in t}
    first = max(pads["P_pmod"], pads["P_spare"])
    w = model.World(world, getattr(model, wires)(first))
    here = {"chicago": pi.Pi, "adelaide": pi.Pi5, "quiet": pi.Pi5}.get(wires)
    return model.Port(w), here and model.Pi(w, here), model.Usb(w, first + 24) if wires == "desk" else None


def connect(log, args, board, here):
    """serial device of a board which holds our bitstream"""
    if here:
        here.free()         # no wire may be driven from two sides while a board loads
    if not args.loaded:
        load(log, board, args.bit, lambda: alone(log, args, here))
        alone(log, args, here, past=False)
    path = args.port or ("/dev/ttyAMA0" if LOADERS[board] is load_acorn else next(iter(line.ports()), None))
    if not path:
        raise line.Lost("no serial device found, plug a board in or name one with --port")
    log("serial device", path)
    if here:
        log(here.name, "called", platform.node())
        here.enable()
    return line.Port(path)


def table(rows):
    wide = [max(len(r[i]) for r in rows) for i in range(2)]
    return "\n".join("  ".join([r[0].ljust(wide[0]), r[1].ljust(wide[1]), r[2]]).rstrip() for r in rows)


def one(log, state, entry, seed):
    """result of one check, a skipped or failed one with its reason"""
    name, rule, with_pi, real, limit, check = entry
    log.name = name
    log("rule", rule)
    try:
        if with_pi and not state.pi:
            raise checks.Skip("no Raspberry Pi")
        if real and not state.real:
            raise checks.Skip("needs a real Raspberry Pi")
        state.rnd = random.Random(f"{seed} {name}")
        if state.real:
            signal.setitimer(signal.ITIMER_REAL, limit + 60 * state.minutes * name.startswith(("lottery", "pair", "learn", "tight")))
        try:
            got = "passed", check(state)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    except (checks.Skip, pi.Missing) as e:
        got = "skipped", str(e)
    except checks.Fail as e:
        got = "failed", str(e)
    except Exception as e:
        log(traceback.format_exc())
        got = "failed", f"{type(e).__name__}, {e}"
    log("result", *got)
    return name, *got


def sockets(state, pins):
    """names of pins for wires of a person"""
    if len(state.board["pins"]) < len(pins):
        raise line.Lost(f"this board has {len(state.board['pins'])} free pins and {len(pins)} are needed, take another board")
    return " ".join(state.label(p) for p in pins)


def find(log, state, pins=range(8)):
    """probe.s on eight wires of a board whose parts say nothing"""
    b, log.name, known, n = state.b, "find", 0, 0
    print(f"put up to 8 wires of a 3.3 V board on {sockets(state, pins)}, each through 1 kohm, and join both grounds")
    state.fresh()
    for i, pin in enumerate(pins):
        b.join(f"uio{i}", pin)
    state.begin(state.build("probe"))
    for kind in (1, 2, 3):                  # wires of a part are left alone from then on
        for got in checks.search(state, kind, known, wait=30):
            text = checks.part_in_words(state, got, pins)
            log(text, got)
            print(text, flush=True)
            for i in range(2 if got[0] in (2, 4) else 4):
                known |= 1 << (got[1] >> 4 * i & 15) & 255
            n += 1
    print(f"{n} chips found")
    return 0


def follow(log, state, pins=(0, 1, 2, 3)):
    """nine.s on four wires of any device, until ctrl c"""
    b, port, log.name = state.b, state.port, "name"
    prog = checks.nine_program(state)
    print(f"put wires of a device on {sockets(state, pins)}, join both grounds, and stop with ctrl c")
    while True:
        state.fresh()
        for i, pin in enumerate(pins):
            b.hear(f"uio{i}", pin)
        checks.start_nine(state, prog)
        got = []
        while len(got) < 2:
            got += b.drain(1, 2 - len(got), wait=1)
        said = checks.nine_said(got)
        text = checks.in_words(state, said, prog.data, pins)
        log(text, got)
        print(text, flush=True)
        last = port.now()
        while port.now() - last < 3:        # quiet for 3 s, so another device may come
            words = b.pull(1)
            if words:
                last = port.now()
                log("words", words)
                print(checks.traffic(said[0], words), flush=True)
            else:
                port.sleep(port.gap)


def main():
    names = [b["name"] for b in checks.BOARDS.values()]
    args, about = options(names), info()
    if args.list:
        print(table([("check", "needs", "rule")] + [
            (name, "Raspberry Pi" if with_pi else "", rule) for name, rule, with_pi, *_ in checks.CHECKS]))
        return 0
    if args.look:
        return look.main()
    only = args.only and [n.strip() for n in args.only.split(",")]
    unknown = [n for n in only or [] if n not in [c[0] for c in checks.CHECKS]]
    if unknown:
        sys.exit(f"no check has name {unknown[0]}, look at --list")
    board = args.board or about.get("board", "arty")
    now = datetime.datetime.now(datetime.timezone.utc)
    log = Log(args.log or f"bench_{board}_{now:%Y%m%d_%H%M%S}.log")
    kind = "SIMULATION, no hardware" if args.model else "HARDWARE"
    if "pts" in (args.port or ""):
        kind = "TEST of this script, no hardware"
    log(kind, now.isoformat(timespec="seconds"))
    log("python", platform.python_version(), platform.architecture()[0], platform.system(), platform.release(), platform.machine())
    if os.path.isfile(checks.HERE):
        with open(checks.HERE, "rb") as f:
            log("file", os.path.basename(checks.HERE), "sha256", hashlib.sha256(f.read()).hexdigest())
    for name in ("bench.py", "checks.py", "line.py", "look.py", "pi.py", "lottery.py", "lottery.csv", "pair.py", "frames.py", "pair.csv", "ears.py",
                 "tight.py", "tight.csv"):
        try:
            code = checks.asset("__main__.py" if name == "bench.py" and os.path.isfile(checks.HERE) else name)
            log("script", name, "sha256", hashlib.sha256(code).hexdigest())
        except checks.Skip as e:
            log("script", e)
    seed = args.seed if args.seed is not None else int(time.time())
    log("build", json.dumps(about), "seed", seed)
    rows, tidy, code = [], [], None
    bauds = sorted({b["baud"] for b in checks.BOARDS.values()},
                   key=lambda v: v != checks.BOARDS[names.index(board) + 1]["baud"])
    for s in SIGNALS:
        signal.signal(s, end)
    signal.signal(signal.SIGALRM, late)
    here = None if args.model else pi.found()
    try:
        alone(log, args, here)
        if args.model:
            port, helper, usb = simulated(*args.model)
        else:
            if here:                        # from now on we move wires, and give each back whatever happens
                guard = Guard(here, bauds)
                tidy += [here.free, here.back, guard.done]
            port, helper, usb = connect(log, args, board, here), here, line.Usb()
        bench = line.Bench(port).hello(bauds)
        if here:
            guard.holds(port.path)
        if args.loaded:
            bench.forget()
        state = checks.Run(bench, helper, usb, random.Random(seed), log)
        tidy = [lambda: bench.hello(bauds), bench.forget, port.close, *tidy]
        state.commit = os.environ.get("COMMIT") or about.get("commit")
        state.numbers, state.draw = args.numbers, args.draw
        state.minutes, state.alone = args.minutes, lambda: alone(log, args, here, past=False)
        log("board", state.board["name"], "raspberry pi", helper.name if helper else "none")
        print(f"{kind}, {state.board['name']}, {helper.name if helper else 'no Raspberry Pi'}", flush=True)
        if args.find:
            code = find(log, state)
        if args.name:
            follow(log, state)
        started = port.now()
        for entry in checks.CHECKS:
            if args.find or only and entry[0] not in (*only, "who", "wires"):
                continue
            alone(log, args, here, past=False)
            begin = port.now()      # a simulated board has a clock of its own
            rows.append(one(log, state, entry, seed))
            name, result, text = rows[-1]
            print(f"{name:13} {result:8} {text}, {port.now() - begin:.1f} s", flush=True)
            if result == "failed":
                bench.hello(bauds)      # stops this run if our bridge is gone
                state.miss([])
        log("checks took", round(port.now() - started, 1), "s")
        if args.model:
            log("wires fought, longest clocks, where, bad serial bytes", port.world.do("faults"))
    except Ended as e:
        log("stopped by", e)
        rows.append(("run", "failed", f"stopped by {e}"))
        code = 0 if args.name or args.find else None
    except (line.Lost, checks.Fail, OSError) as e:
        log("stopped", traceback.format_exc())
        rows.append(("run", "failed", f"stopped, {e}"))
    finally:
        for s in (*SIGNALS, signal.SIGALRM):
            signal.signal(s, signal.SIG_IGN)
        for step in tidy:
            try:
                step()
            except Exception:
                log("could not tidy", traceback.format_exc())
    if code is not None:
        print(f"\nstopped, raw log is {os.path.abspath(log.path)}")
        return code
    count = {k: sum(r[1] == k for r in rows) for k in ("passed", "failed", "skipped")}
    log.name = "end"
    for row in [("check", "result", "measured"), *rows]:
        log(*row)
    total = ", ".join(f"{n} {k}" for k, n in count.items())
    log(total)
    print(f"\n{table([('check', 'result', 'measured'), *rows])}\n\n{total}, raw log is {os.path.abspath(log.path)}")
    try:
        picture = f"{os.path.splitext(log.path)[0]}.svg"
        if draw.save(picture, [log.path]):
            print(f"recorded levels are drawn in {os.path.abspath(picture)}")
    except Exception:       # results stand without a picture
        log(traceback.format_exc())
    if here:
        print("on a public bench, copy this log to your own computer, "
              "and press Reset on this board's page only if --look finds nobody")
    return int(count["failed"] > 0 or not count["passed"])


if __name__ == "__main__":
    sys.exit(main())
