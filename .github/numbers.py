"""prints size, speed and power of a finished layout, then pins past a limit of slew, load or fanout"""

import glob
import json
import re
import sys

run = sys.argv[1]
wanted = re.compile(r"^(design__(core|die|instance)__area$|design__instance__(area|count)__(stdcell|macros)$|design__instance__utilization$"
                    r"|timing__(setup|hold)__ws__corner|timing__clock__fmax.*corner|design__max_.*_violation__count__corner"
                    r"|power__.*__total$|route__(wirelength|vias)$|route__drc_errors$|route__antenna_violation__count$)")
for name, value in sorted(json.load(open(f"{run}/final/metrics.json")).items()):
    if wanted.search(name):
        print(f"{value:<24} {name}")

for report in sorted(glob.glob(f"{run}/*stapostpnr*/*/checks.rpt")):
    limits = open(report).read().split("-violators", 1)[-1].split("report_parasitic_annotation", 1)[0]
    for limit, rows in re.findall(r"^(max \w+)\n(.*?)(?=^max |\Z)", limits, re.M | re.S):
        past = [line for line in rows.splitlines() if "VIOLATED" in line]
        if past:
            print(f"\n{report.split('/')[-2]}, {len(past)} pins past {limit}")
            print("\n".join(past[:15]))

# shapes which Magic calls an illegal overlap, by what it says and where
for path in glob.glob(f"{run}/*magic-spiceextraction/feedback.txt"):
    text = open(path).read()
    notes = {}
    for x0, y0, x1, y1, said in re.findall(r"box\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*\n\s*feedback add\s+(.*)", text):
        notes.setdefault(said, []).append((x0, y0, x1, y1))
    print(f"\nMagic feedback, {len(text.splitlines())} lines, {sum(map(len, notes.values()))} shapes")
    for said, boxes in notes.items():
        print(len(boxes), said)
        print("\n".join(" ".join(b) for b in boxes[:110]))
    print("\n".join(text.splitlines()[:12]))
