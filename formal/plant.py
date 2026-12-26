#!/usr/bin/env python3
"""plant one bug at a time and check that some proof fails"""

import pathlib
import subprocess
import sys

BUGS = [
    # name, file, old text, new text
    ("pins before alone", "thread.v", "assign dw = alive & act &", "assign dw = alive &"),
    ("clock before alone", "thread.v", "assign cw = alive & act &", "assign cw = alive &"),
    ("dead copy still drives", "thread.v", "assign dw = alive & act &", "assign dw = act &"),
    ("wrong guess kept", "thread.v", "dd <= (dd | drv_d) & ~act & ~fell;", "dd <= (dd | drv_d) & ~act;"),
    ("push before alone", "core.v", "y_push | y_pull | y_pin |", "y_pull | y_pin |"),
    ("irq before alone", "core.v", "y_spawn | y_irq | y_solo", "y_spawn | y_solo"),
    ("store before alone", "core.v", "((is_st & ~ea[9]) | y_push", "(y_push"),
    ("private store elsewhere", "core.v", "{1'b1, x_tid, ea[3:0]}", "{1'b1, ea[7:0]}"),
    ("mark before alone", "core.v", "y_solo |\n                          y_tape)", "y_solo)"),
    ("whole family dies", "family.v", "(others | lower)", "1'b1"),
    ("nobody dies", "family.v", "(refute[t] & (others | lower))", "(refute[t] & 1'b0)"),
    ("last two both die", "family.v", "(others | lower)", "(|same[t])"),
    ("cut hits strangers", "family.v", "(cut_id != t[3:0]) & same[t][cut_id]", "(cut_id != t[3:0])"),
    ("fork over a live slot", "family.v", "f_sel[t] = ~alive[t] & (cnt[t] < f_n);", "f_sel[t] = (cnt[t] < f_n);"),
    ("copy misses a register", "thread.v", "{l_y, l_z, l_p, l_q, l_hr, l_h, l_d}", "{l_y, l_z, l_q, l_q, l_hr, l_h, l_d}"),
    ("handler skipped", "thread.v", "else pc <= h;", "else pc <= pc;"),
    ("late event hidden", "thread.v", "if (go & is_time & ~m_tape & (now != d)) late <= 1'b1;", ""),
    ("event one clock late", "thread.v", "wire hit = ~age[16];", "wire hit = ~age[16] & |age[15:0];"),
]

here = pathlib.Path(__file__).parent
missed = 0
for name, file, old, new in BUGS:
    path = here.parent / "src" / file
    good = path.read_text()
    if old not in good:
        sys.exit(f"{name} no longer matches {file}, update this list")
    path.write_text(good.replace(old, new, 1))
    out = subprocess.run(["sby", "-f", "core.sby", "hunt"], cwd=here, capture_output=True, text=True).stdout
    path.write_text(good)
    seen = sorted({line.split("ssert failed in ")[1] for line in out.splitlines() if "ssert failed in " in line})
    ok = "DONE (FAIL" in out
    missed += not ok
    print(f"{'caught' if ok else 'missed':7} {name:28} {' | '.join(seen)[:160]}", flush=True)
    if "DONE (ERROR" in out:
        print(out[-1500:])
sys.exit(f"{missed} planted bugs were missed" if missed else 0)
