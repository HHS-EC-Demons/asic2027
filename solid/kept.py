"""every level is known and each register that knows something sooner keeps its rule, in our source and not in broken copies of it"""

import pathlib
import shutil
import subprocess
import sys

FAULTS = [
    ("none", "", ""),
    ("a dead thread stays", "{N{d_v & ~d_host}} & ~die &", "{N{d_v & ~d_host}} &"),
    ("a host counts as a thread", "{N{d_v & ~d_host}} & ~die", "{N{d_v}} & ~die"),
    ("a slot beside it", "1'b1} << d_tid);", "1'b1} << (d_tid ^ 4'd1));"),
    ("another count after reset", "{4'b1000, 5'd2}", "{4'b1000, 5'd3}"),
    ("a fork counts as a spawn", "x_n <= d_fork ? d_insn[4:0] : 5'd2;", "x_n <= 5'd2;"),
]
LOOK = """
import sys; sys.path.insert(0, "formal"); import equal
net = equal.source(sys.argv[1]); net.merge(); equal.tie(net, net, {}); net.doubt()
opens = {n: net.sure[at] for n, (at, _) in net.want.items() if at in net.sure}
spot = {}
same = equal.same
def telling(inputs, **sides):
    good = same(inputs, spot, **sides)
    if spot:
        print("high are", *sorted(n for n, v in spot.items() if v and any(w in n for w in ("x_", "tid", "d_v", "die", "root", "host")))[:80])
    return good
equal.same = telling
if not equal.known(net, opens, 14): equal.stop("no proof")
print("PROVED every level known and every rule kept")
"""
bad = 0
for name, was, now in FAULTS:
    shutil.rmtree("broken", ignore_errors=True)
    shutil.copytree("src", "broken")
    core = pathlib.Path("broken/core.v")
    text = core.read_text()
    if was:
        assert text.count(was) == 1, f"{name}, {text.count(was)} places"
        core.write_text(text.replace(was, now))
    run = subprocess.run([sys.executable, "-c", LOOK, "broken"], capture_output=True, text=True)
    last = ((run.stdout + run.stderr).strip().splitlines() or ["nothing"])[-1][:200]
    print(name, "|", run.returncode, "|", last, flush=True)
    if (run.returncode == 0) != (not was):
        print("\n".join((run.stdout + run.stderr).splitlines()[-30:]))
        bad += 1
sys.exit(f"{bad} of these went wrong" if bad else 0)
