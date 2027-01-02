"""slack at three corners and memory pins past their limits after some step

edges.py run layout.odb timing.sdc [wires.spef]    runs edges.tcl with libraries of our pdk
edges.py show edges.log                            reads what it said
"""

import glob
import os
import re
import subprocess
import sys

CORNERS = {"slow": ("slow_1p08V_125C",) * 2, "typ": ("typ_1p20V_25C",) * 2, "fast": ("fast_1p32V_m40C", "fast_1p32V_m55C")}


def libs(ref, corner):
    cells, memories = CORNERS[corner]
    return " ".join([f"{ref}/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{cells}.lib",
                     *(f"{ref}/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x{n}_c2_bm_bist_{memories}.lib" for n in (16, 32))])


def run(odb, sdc, *spef):
    ref = sorted(glob.glob("/home/runner/.ciel/ciel/ihp-sg13/versions/*/ihp-sg13cmos5l/libs.ref") + glob.glob("/home/runner/pdk/ihp-sg13cmos5l/libs.ref"))[0]
    words = {"ODB": odb, "SDC": sdc} | {f"LIBS_{c}": libs(ref, c) for c in CORNERS} | ({"SPEF": spef[0]} if spef else {})
    here = os.getcwd()
    done = subprocess.run(["docker", "run", "--rm", "-v", f"{here}:{here}", "-w", here, "-v", "/home/runner:/home/runner",
                           *(x for k, v in words.items() for x in ("-e", f"{k}={v}")), "ghcr.io/librelane/librelane:3.1.0",
                           "openroad", "-no_splash", "-exit", "solid/edges.tcl"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    show(done.stdout)


def show(text):
    if "LIMIT end end" not in text:
        print(text[-1500:])
        sys.exit("no list of limits")
    print(*re.findall(r"^WIRES .*", text, re.M))
    print("| corner | setup ns | hold ns |\n|---|---|---|")
    for corner, setup, hold in re.findall(r"^CORNER (\w+) (\S+) (\S+)$", text, re.M):
        print(f"| {corner} | {float(setup):.3f} | {float(hold):.3f} |")
    for corner, limit, body in re.findall(r"^LIMIT (\w+) (\w+)\n(.*?)(?=^LIMIT)", text, re.M | re.S):
        past = [line.split() for line in body.splitlines() if "VIOLATED" in line]
        ours = [x for x in past if ".ram/" in x[0]]
        names = " ".join(f"{x[0].split('.ram/')[0].split('.')[-1]}/{x[0].rsplit('/', 1)[1]}={x[2]}>{x[1]}" for x in ours)
        print(f"PAST {corner} {limit} {len(past)} pins, {len(ours)} at memories", names[:900])


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "run":
        run(*rest)
    else:
        show(open(rest[0]).read())
