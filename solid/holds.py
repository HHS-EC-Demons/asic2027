"""counts flops with little hold slack in a finished layout in made/, holds.py [MOST]"""
import re
import sys

import check

most = float(sys.argv[1]) if len(sys.argv) > 1 else .2
bad = 0
for corner in check.CORNERS:
    code, log = check.tool({"LIBS": check.libs(corner), "LAYOUT": check.layout(), "CORNER": corner, "MOST": most}, "sta", "-no_splash", "-exit", "solid/holds.tcl")
    if code or "HOLDS end" not in log:
        bad = 1
        print(log[-3000:])
        continue
    rows = sorted((float(a), b, c, d) for a, b, c, d in re.findall(r"^HOLD \w+ (\S+) (\S+) (\S+) (\S+)$", log, re.M))
    print(f"{corner}, ends with hold slack below", ", ".join(f"{x:.2f} ns {sum(r[0] < x for r in rows)}" for x in (.04, .06, .08, .1, .12, .15, .18) if x <= most))
    for slack, start, end, room in rows[:12]:
        print(f"  {slack:.3f} ns from {start} to {end}, setup slack {room}")
    if corner == "fast":
        print(log.split("HOLD fast")[-1].split("\n", 1)[-1][:9000])
sys.exit(bad)
