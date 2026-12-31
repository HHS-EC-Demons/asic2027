# SPDX-License-Identifier: Apache-2.0
"""plays traffic of all our protocol tests to our naming program, where only nine protocols should get a name

python3 signals/others.py save 1/8 folder               # runs tests and keeps levels of each pad
python3 signals/others.py play 1/2 part.csv folder      # hides each case on four pads, a program may follow
python3 signals/others.py table part*.csv
"""
import collections
import concurrent.futures
import csv
import gzip
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
import types
from xml.etree import ElementTree

HERE = pathlib.Path(__file__).resolve().parent
TEST = HERE.parent / "test"

# tests of our chip itself, and of programs which hear hidden devices already
INSIDE = """asm converge crc fair fuzz fuzz_guess fuzz_idle host host_random identify identify_dull identify_inverted idle
            isolation loose model nine nine_late nine_noise number oracle pads stream stuff take tape""".split()
# tests of our chip's own parts or of nine.s, and tests with many protocols at once, where no one name is right
APART = "busy catalogue clean delays nine_text reset together".split()
NINE = {"uart": "uart uart_slow midi docs soon", "spi": "spi spi_kinds flash flash_pads rules",
        "i2c": "i2c i2c_bus i2c_targets", "usb": "usb usb_host", "ethernet": "eth", "jtag": "jtag", "swd": "swd",
        "ps2": "ps2 ps2_pulses ps2_spikes", "can": "can can_arbitration can_rate can_rate_noise can_send"}
# protocols whose frames are plain uart or spi frames, so this name is right for a wire
MADE_OF = {"uart": "dmx lin lin_resp lin_slow modbus modbus_slow rs485", "spi": "sdcard"}
GROUPS = "our nine protocols", "protocols made of uart or spi frames", "other protocols"
FIELDS = "case group want answer ms wires".split()
MS, CLK = 40, 60e6


def place(module):
    """group of a test, and a name which is right for its traffic"""
    if module in APART:
        return "left out", ""
    for group, names in zip(GROUPS, (NINE, MADE_OF)):
        for kind, modules in names.items():
            if module in modules.split():
                return group, kind
    return GROUPS[2], ""


def changes(file):
    """times in ns with levels of uio0 to uio7, ui0 to ui4 and uo0 to uo5, our host port left out"""
    ids, now, out, at = {}, {"ui": 255, "uo": 255, "io": 255}, [], 0
    for line in open(file):
        w = line.split()
        if not w:
            continue
        if w[0] == "$var" and w[4] in now:
            ids[w[3]] = w[4]
        elif w[0][0] == "#":
            at = int(w[0][1:]) / 1e3        # times are in ps
        elif w[0][0] == "b" and w[1] in ids:
            v = w[0][1:]
            now[ids[w[1]]] = int(re.sub("[xz]", "1", v.rjust(8, v[0] if v[0] in "xz" else "0")), 2)
            row = [at, now["io"] | (now["ui"] & 31) << 8 | (now["uo"] & 63) << 16]
            if out and out[-1][0] == at:
                out[-1] = row
            elif not out or out[-1][1] != row[1]:
                out.append(row)
    return out


def save(module, folder):
    """one file with levels of each case in a test"""
    with tempfile.TemporaryDirectory() as tmp:
        plus = f"+pads={tmp}/pads.vcd"
        ran = subprocess.run(["make", "FST=", f"SIM_BUILD={tmp}/build", f"COCOTB_RESULTS_FILE={tmp}/results.xml",
                              f"COCOTB_PLUSARGS={plus}", f"PLUSARGS={plus}"], cwd=TEST, capture_output=True, text=True,
                             env=dict(os.environ, PWD=str(TEST), COCOTB_TEST_MODULES=f"test_{module}"))
        if not os.path.exists(f"{tmp}/results.xml"):
            raise SystemExit(f"{module} gave no results, {ran.stderr[-300:]}")
        rows, cases = changes(f"{tmp}/pads.vcd"), {}
        for c in ElementTree.parse(f"{tmp}/results.xml").iter("testcase"):
            said = {p.get("name"): p.get("value") for p in c.iter("property")}
            if "sim_time_stop" not in said:     # a skipped case
                continue
            start, end = float(said["sim_time_start"]), float(said["sim_time_stop"])
            cases[c.get("name")] = [[round(t - start, 1), v] for t, v in rows if start <= t < end]
    with gzip.open(pathlib.Path(folder, f"{module}.json.gz"), "wt") as f:
        json.dump(cases, f, separators=(",", ":"))
    return f"{module} has {len(cases)} cases"


def hide(rows, r):
    """clocks and levels of four pads, which get four busiest wires in any order, again and again with rests between"""
    count = collections.Counter(b for (_, v), (_, w) in zip(rows, rows[1:]) for b in range(22) if (v ^ w) >> b & 1)
    busy = sorted(count, key=lambda b: (-count[b], b))[:4]
    pads, idle, seen = r.sample(range(4), len(busy)), 0xF0 | r.randrange(16), []
    for t, v in rows:
        x = idle
        for b, p in zip(busy, pads):
            x = x & ~(1 << p) | (v >> b & 1) << p
        if not seen or seen[-1][1] != x:
            seen.append((t, x))
    if len(seen) < 2:
        return [], ""
    first = seen[1][0] - 20000
    out, t = [(0, seen[0][1])], r.uniform(1e4, 9e5)
    while t < MS * 1e6:
        for at, x in seen:
            k = int((t + max(0, at - first)) * CLK / 1e9)
            if out[-1][0] == k:
                out[-1] = (k, x)
            elif out[-1][1] != x:
                out.append((k, x))
        t += seen[-1][0] - first + r.choice([3e4, 2e5, 1e6]) * r.uniform(0.3, 1.7)
    names = [f"uio{b}" if b < 8 else f"ui{b - 8}" if b < 16 else f"uo{b - 16}" for b in busy]
    return [c for c in out if c[0] < MS * CLK / 1e3], " ".join(f"{n} on {p}" for n, p in zip(names, pads))


def play(job):
    import numpy
    import readers
    import replay
    file, name, rows, program = job
    module = file.name.split(".")[0]
    group, want = place(module)
    out = {"case": f"{module} {name}", "group": group, "want": want}
    at, out["wires"] = hide(rows, random.Random(f"{module} {name}"))
    if not at:
        return {**out, "group": "no traffic"}
    args = types.SimpleNamespace(play=str(HERE / "obj" / "play"), kept=str(HERE / "obj" / "kept"), most=2)
    nine = readers.READERS["nine"]
    words, _, _ = replay.play(args, replay.frames(nine, program), numpy.array(at, "u8"), int(MS * CLK / 1e3))
    answer, _ = nine.read([w for _, w in words])
    if answer:
        out["answer"] = answer.kind + (f" {answer.rate}" if answer.rate else "")
        out["ms"] = round((words[1][0] - at[1][0]) / CLK * 1e3, 2)
    return out


def table(rows):
    print("| traffic | programs | cases | right name | no name | wrong name |", "|---" * 6 + "|", sep="\n")
    for group in GROUPS:
        mine = [r for r in rows if r["group"] == group]
        got = collections.Counter("none" if not r["answer"] else r["answer"].split()[0] == r["want"] for r in mine)
        print(f"| {group} | {len({r['case'].split()[0] for r in mine})} | {len(mine)} | {got[True]} | {got['none']} | {got[False]} |")
    print()
    for r in rows:
        if r["answer"] and r["answer"].split()[0] != r["want"]:
            print("wrong name,", ", ".join(f"{k} {r[k]}" for k in ("case", "answer", "ms", "wires")))
    print("without traffic", *(r["case"] for r in rows if r["group"] == "no traffic"), sep=", ")


def main():
    what, *rest = sys.argv[1:]
    if what == "table":
        return table([r for f in rest for r in csv.DictReader(open(f))])
    part, parts = map(int, rest.pop(0).split("/"))
    if what == "save":
        os.makedirs(rest[0], exist_ok=True)
        todo = sorted(p.stem[5:] for p in TEST.glob("test_*.py") if p.stem[5:] not in INSIDE)[part - 1::parts]
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
            for line in pool.map(lambda m: save(m, rest[0]), todo):
                print(line, flush=True)
        return
    out, folder, program = [*rest, None][:3]
    files = sorted(pathlib.Path(folder).glob("*.json.gz"))
    todo = [(f, name, rows, program) for f in files for name, rows in json.load(gzip.open(f)).items()][part - 1::parts]
    if not todo:
        raise SystemExit(f"{folder} holds no saved traffic, run save first")
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool, open(out, "w", newline="") as f:
        file = csv.DictWriter(f, FIELDS, restval="", lineterminator="\n")
        file.writeheader()
        for r in pool.map(play, todo):
            file.writerow(r)
            print(*r.values(), sep=", ", flush=True)


if __name__ == "__main__":
    main()
