#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants one fault at a time in resting slots, and rest.py or still.py has to find each

usage plant_rest.py OLD NEW, two folders of rtl, as for rest.py
"""

import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
# faults someone could see, name, file, old text, new text
REST = [
    ("a thread rests", "thread.v", "awake = alive | run", "awake = run"),
    ("parent of a copy rests", "thread.v", "fill | sent | near", "fill | near"),
    ("copy on its way rests", "thread.v", "run | fill | sent", "run | sent"),
    ("count of a dead thread stops", "thread.v", "ago <= ago_n;", "if (awake) ago <= ago_n;"),
    ("late flag of a dead thread lost", "thread.v", "late <= 1'b0;\n      {run, str, ph, first, sk, rf} <= 6'd0;\n      w <=",
     "{run, str, ph, first, sk, rf} <= 6'd0;\n      w <="),
]
# faults of a signal which stops clocks, and one of a register which still moves
STILL = [
    ("start does not wake a slot", "thread.v", "sent | near | wb_en", "sent | wb_en"),
    ("first write does not", "thread.v", "near | wb_en | wb_yen", "near | wb_yen"),
    ("second write does not", "thread.v", "near | wb_en | wb_yen", "near | wb_en"),
    ("count stops early", "thread.v", "counts = awake | ~far", "counts = awake | ~hit"),
    ("edge detector still moves", "thread.v", "      if (awake) begin\n        ckd <= ck;", "      ckd <= ck;\n      if (awake) begin"),
    ("blocked thread still wakes", "thread.v", "wake & awake", "wake"),
    ("fork does not wake a slot", "core.v", "near = h_start | (x_v & (y_fork | y_spawn))", "near = h_start | (x_v & y_spawn)"),
    ("clock count skips a carry", "core.v", "now_moves = &now[3:0]", "now_moves = (&now[3:0]) & ~now[4]"),
    ("pull by a host leaves its queue", "core.v", "ends_move = x_v | h_push | h_pull", "ends_move = x_v | h_push"),
    ("slot 13 cannot move a wire", "core.v", "levels_move = |alive", "levels_move = |alive[12:0]"),
    ("mark does not start a wait", "tape.v", "dt_moves = on | mark | ~&dt", "dt_moves = on | ~&dt"),
    ("tape time skips a carry behind", "tape.v", "tn_moves = ~live | (&tn[3:0])", "tn_moves = &tn[3:0]"),
    ("answer comes to a quiet host", "host.v", "asks | h_done |", "asks |"),
]


def main(old, new):
    missed = 0
    for proof, bugs in (["still.py"], STILL), (["rest.py", old], REST):
        for name, file, text, fault in [("nothing", "thread.v", "", "")] + bugs:
            with tempfile.TemporaryDirectory() as tmp:
                shutil.copytree(new, f"{tmp}/src")
                path = pathlib.Path(tmp, "src", file)
                if text not in path.read_text():
                    sys.exit(f"{name} no longer matches {file}, update this list")
                path.write_text(path.read_text().replace(text, fault, 1))
                script, *more = proof
                made = [str(pathlib.Path(p).resolve()) for p in more]
                words = ["python3", str(HERE.resolve() / script), *made, f"{tmp}/src"] + ["all"] * (script == "still.py")
                out = subprocess.run(words, cwd=tmp, capture_output=True, text=True)
            lines = (out.stdout + out.stderr).strip().splitlines() or ["nothing at all"]
            said = ([line for line in lines if line.startswith(("PROVED", "FAIL"))] or lines)[-1][:230]
            right = said.startswith("PROVED" if not text else "FAIL")
            missed += not right
            print(f"{'ok' if right else 'missed':7} {script:9} {name:36} {said}", flush=True)
    sys.exit(f"{missed} went wrong" if missed else 0)


if __name__ == "__main__":
    main(*sys.argv[1:])
