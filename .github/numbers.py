"""prints size, speed and power of a finished layout, then pins past a limit of slew, load or fanout"""

import glob
import json
import os
import re
import sys

run = sys.argv[1]
wanted = re.compile(r"^(design__(core|die|instance)__area$|design__instance__(area|count)__(stdcell|macros)$|design__instance__utilization$"
                    r"|timing__(setup|hold)__ws__corner|timing__clock__fmax.*corner|design__max_.*_violation__count__corner"
                    r"|power__.*__total$|route__(wirelength|vias)$|route__drc_errors$|route__antenna_violation__count$)")
try:
    metrics = json.load(open(f"{run}/final/metrics.json"))
except FileNotFoundError:  # a trial ends right after its last timing report
    metrics = json.load(open(max(glob.glob(f"{run}/*stapostpnr*/state_out.json"))))["metrics"]
for name, value in sorted(metrics.items()):
    if wanted.search(name):
        print(f"{value:<24} {name}")

sizes = [m.groups() for f in sorted(glob.glob(f"{run}/*yosys-synthesis*/**/*", recursive=True)) if os.path.isfile(f)
         for m in re.finditer(r"Chip area for module [^\n]*: ([\d.]+)\s+of which used for sequential elements: ([\d.]+)",
                              open(f, errors="ignore").read())]
if sizes:
    cells, flops = max((float(a), float(b)) for a, b in sizes)
    print(f"{cells:<24} area of cells after synthesis, {flops} of it in registers")

for report in sorted(glob.glob(f"{run}/*stapostpnr*/*/checks.rpt")):
    limits = open(report).read().split("-violators", 1)[-1].split("report_parasitic_annotation", 1)[0]
    for limit, rows in re.findall(r"^(max \w+)\n(.*?)(?=^max |\Z)", limits, re.M | re.S):
        past = [line for line in rows.splitlines() if "VIOLATED" in line]
        if past:
            print(f"\n{report.split('/')[-2]}, {len(past)} pins past {limit}")
            if limit == "max slew":
                print(f"{sum(float(line.split()[2]) > 2.5074 for line in past)} of these past 2.5074 ns, where tables of our cell library end")
            print("\n".join(past[:15]))
