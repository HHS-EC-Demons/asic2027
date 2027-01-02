"""slack at three corners and memory pins past their limits after some step

edges.py run layout.odb timing.sdc [wires.spef]    runs edges.tcl with libraries of our pdk
edges.py show edges.log                            reads what it said
edges.py row NAME state_out.json harden.log        both, and one row of a table of trials
"""

import glob
import json
import os
import re
import subprocess
import sys

CORNERS = {"slow": ("slow_1p08V_125C",) * 2, "typ": ("typ_1p20V_25C",) * 2, "fast": ("fast_1p32V_m40C", "fast_1p32V_m55C")}


def libs(ref, corner):
    cells, memories = CORNERS[corner]
    return " ".join([f"{ref}/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{cells}.lib",
                     *(f"{ref}/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x{n}_c2_bm_bist_{memories}.lib" for n in (16, 32))])


def said(odb, sdc, *spef):
    ref = sorted(glob.glob("/home/runner/.ciel/ciel/ihp-sg13/versions/*/ihp-sg13cmos5l/libs.ref") + glob.glob("/home/runner/pdk/ihp-sg13cmos5l/libs.ref"))[0]
    words = {"ODB": odb, "SDC": sdc} | {f"LIBS_{c}": libs(ref, c) for c in CORNERS} | ({"SPEF": spef[0]} if spef else {})
    here = os.getcwd()
    done = subprocess.run(["docker", "run", "--rm", "-v", f"{here}:{here}", "-w", here, "-v", "/home/runner:/home/runner",
                           *(x for k, v in words.items() for x in ("-e", f"{k}={v}")), "ghcr.io/librelane/librelane:3.1.0",
                           "openroad", "-no_splash", "-exit", "solid/edges.tcl"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return done.stdout


def run(*files):
    show(said(*files))


def slacks(text):
    return {corner: (float(setup), float(hold)) for corner, setup, hold in re.findall(r"^CORNER (\w+) (\S+) (\S+)$", text, re.M)}


def past(text):
    """pins past each limit at each corner, and which of these are at memories"""
    out = {}
    for corner, limit, body in re.findall(r"^LIMIT (\w+) (\w+)\n(.*?)(?=^LIMIT)", text, re.M | re.S):
        rows = [line.split() for line in body.splitlines() if "VIOLATED" in line]
        out[corner, limit] = rows, [x for x in rows if ".ram/" in x[0]]
    return out


def row(name, state, log):
    """| name | too many tracks after each global routing | setup | hold | pins past edge and load limits, at memories | cells | area |"""
    at, log = json.load(open(state)), open(log, errors="replace").read()
    text = said(at["odb"], at["sdc"])
    if "LIMIT end end" not in text:
        return print(f"| {name} | no list of limits |\n", text[-1500:])
    over = [int(n) for n in re.findall(r"^[| ]*Total\s+\d+\s+\d+\s+[\d.]+%\s+\d+\s*/\s*\d+\s*/\s*(\d+)", log, re.M)]
    ends, pins, metrics = slacks(text), past(text), at["metrics"]
    print("|", " | ".join([
        name, " ".join(map(str, over)), *(" ".join(f"{ends[c][k]:.3f}" for c in CORNERS) for k in (0, 1)),
        *(", ".join(f"{len(pins[c, limit][0])} ({len(pins[c, limit][1])})" for c in CORNERS) for limit in ("max_slew", "max_capacitance")),
        *(str(round(float(metrics.get(f"design__instance__{k}__stdcell", 0)))) for k in ("count", "area"))]), "|")
    for (corner, limit), (_, ours) in pins.items():
        if ours:
            print(f"     {corner} {limit} at memories", *(f"{x[0].split('.ram/')[0].split('.')[-1]}/{x[0].rsplit('/', 1)[1]}={x[2]}>{x[1]}" for x in ours[:12]))


def show(text):
    if "LIMIT end end" not in text:
        print(text[-1500:])
        sys.exit("no list of limits")
    print(*re.findall(r"^WIRES .*", text, re.M))
    print("| corner | setup ns | hold ns |\n|---|---|---|")
    for corner, (setup, hold) in slacks(text).items():
        print(f"| {corner} | {setup:.3f} | {hold:.3f} |")
    for (corner, limit), (rows, ours) in past(text).items():
        names = " ".join(f"{x[0].split('.ram/')[0].split('.')[-1]}/{x[0].rsplit('/', 1)[1]}={x[2]}>{x[1]}" for x in ours)
        print(f"PAST {corner} {limit} {len(rows)} pins, {len(ours)} at memories", names[:900])


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "show":
        show(open(rest[0]).read())
    else:
        {"run": run, "row": row}[what](*rest)
