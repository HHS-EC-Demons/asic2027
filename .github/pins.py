"""edges at some pins of our memories after each step of a flow

pins.py runs/wokwi uploads      with PDK_ROOT set, folder of a flow and a folder for logs
"""

import concurrent.futures
import glob
import os
import re
import subprocess
import sys

CORNERS = {"slow": ("slow_1p08V_125C",) * 2, "typ": ("typ_1p20V_25C",) * 2, "fast": ("fast_1p32V_m40C", "fast_1p32V_m55C")}
RAM = "u_core.u_imem.ram/"
PINS = [RAM + p for p in ("A_BM[0]", "A_BM[16]", "A_ADDR[4]", "A_ADDR[7]", "A_DIN[6]", "A_DIN[22]", "A_DOUT[21]")]


def libs(corner):
    cells, memories = CORNERS[corner]
    base = f"{os.environ['PDK_ROOT']}/ihp-sg13cmos5l/libs.ref"
    return " ".join([f"{base}/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{cells}.lib",
                     *(f"{base}/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x{n}_c2_bm_bist_{memories}.lib" for n in (16, 32))])


def steps(run):
    """each step which wrote a layout of its own, then finished wires"""
    sdc, out = None, []
    for folder in sorted(glob.glob(f"{run}/[0-9]*/"), key=lambda f: int(re.search(r"/(\d+)-[^/]*/$", f)[1])):
        sdc = next(iter(glob.glob(folder + "*.sdc")), sdc)
        name = os.path.basename(folder[:-1])
        odb = glob.glob(folder + "*.odb")
        if odb and sdc and any(word in name for word in ("placement", "repair", "cts", "clocktree", "resizer", "globalrouting", "detailedrouting", "placeshorter")):
            out.append((name, odb[0], sdc, ""))
    spef = glob.glob(f"{run}/final/spef/nom/*.spef")
    if spef:
        out.append(("final", glob.glob(f"{run}/final/odb/*.odb")[0], glob.glob(f"{run}/final/sdc/*.sdc")[0], spef[0]))
    return out


def one(step):
    name, odb, sdc, spef = step
    root = os.getcwd()
    words = dict(ODB=odb, SDC=sdc, SPEF=spef, PINS=" ".join(PINS), **{f"LIBS_{c}": libs(c) for c in CORNERS})
    pdk = os.environ["PDK_ROOT"]
    done = subprocess.run(["docker", "run", "--rm", "-v", f"{root}:{root}", "-v", f"{pdk}:{pdk}", "-w", root, *(x for k, v in words.items() for x in ("-e", f"{k}={v}")),
                           "ghcr.io/librelane/librelane:3.1.0", "openroad", "-no_splash", "-exit", ".github/pins.tcl"], capture_output=True, text=True)
    return done.stdout + done.stderr


def main():
    run, logs = sys.argv[1:]
    os.makedirs(logs, exist_ok=True)
    todo = steps(run)
    print(len(todo), "steps", *(s[0] for s in todo))
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for (name, *_), text in zip(todo, pool.map(one, todo)):
            with open(f"{logs}/{name}.log", "w") as f:
                f.write(text)
            print(f"\n## {name}, {' '.join(re.findall(r'^WIRES .*', text, re.M))}")
            if "LIMIT end end" not in text:
                print(text[-1500:])
                continue
            edges = {(c, p): " ".join(body.split()) for c, p, body in re.findall(r"^EDGE (\w+) (\S+)\n(.*?)(?=^EDGE|^NET|^LOAD|^LIMIT)", text, re.M | re.S)}
            for pin, row in re.findall(r"^NET (\S+) \| (.*)", text, re.M):
                print(f"{pin[len(RAM):]:<11} {row}")
                print("            " + ", ".join(f"{c} {edges.get((c, pin), 'none')}" for c in CORNERS))
            for load in re.findall(r"^LOAD .*", text, re.M):
                print("   ", load)
            for corner, limit, body in re.findall(r"^LIMIT (\w+) (\w+)\n(.*?)(?=^LIMIT)", text, re.M | re.S):
                past = [line.split() for line in body.splitlines() if "VIOLATED" in line]
                ours = [line for line in past if ".ram/" in line[0]]
                print(f"{corner} {limit} {len(past)} past, {len(ours)} at memories", " ".join(f"{x[0].rsplit('/', 1)[1]}={x[2]}" for x in ours[:40]))
                print("   others", " ".join(f"{x[0]}={x[2]} over {x[1]}" for x in past if x not in ours)[:300])
            print("\n".join(re.findall(r"^(?:SLACK|no slack).*", text, re.M)))
            ends = text.partition("ENDS fast")[2].partition("ENDS end")[0]
            rows = [" ".join(line.split()[:1] + line.split()[-1:]) for line in ends.splitlines() if re.search(r"-?\d\.\d+\s*$", line)]
            print("least hold at fast", ", ".join(rows)[:400] or ends[:600])


if __name__ == "__main__":
    main()
