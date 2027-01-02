"""our Hardcaml against gates of a finished layout, which has to pass, and with a fault in a rule, a gate or our Hardcaml, which has to fail

twins.py TWIN.v GATES.v CELLS.lib
"""

import pathlib
import random
import re
import subprocess
import sys

twin, gates, lib = sys.argv[1:]
sys.path.insert(0, "formal")
from twin_faults import change  # noqa: E402

RULES = pathlib.Path("formal/sooner.v")
was = {p: p.read_text() for p in (RULES, pathlib.Path(twin), pathlib.Path(gates))}


def proof(name, path, text):
    path.write_text(text)
    run = subprocess.run([sys.executable, "formal/twin.py", "src", twin, gates, lib], capture_output=True, text=True)
    path.write_text(was[path])
    lines = (run.stdout + run.stderr).strip().splitlines()
    print(f"######## {name}, {'passes' if run.returncode == 0 else 'fails'}", flush=True)
    print("\n".join(line[:260] for line in lines if re.match(r"PROVED|FAIL|\d+ (registers|flip-flops|results|slots)|one wrong|Traceback|\w*Error", line)), flush=True)
    return run.returncode == 0


def swap(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


roll = random.Random(5)
rules, hardcaml, cells = was.values()
lines = hardcaml.split("\n")
spot = roll.choice([n for n, line in enumerate(lines) if re.search(r"assign \S+ = \S+ & \S+;", line)])
spots = [m.start() for m in re.finditer(r"sg13cmos5l_nand2_1\b", cells)]
at = roll.choice(spots)
bad = [proof("a spawn needs no more slots", RULES, swap(rules, "assign x_more = y_fork | y_spawn;", "assign x_more = y_fork;")),
       proof("another count after reset", RULES, swap(rules, "x_insn[4:0] : 5'd2", "x_insn[4:0] : 5'd3")),
       proof(f"a gate at {at} turns from nand to nor", pathlib.Path(gates), cells[:at] + "sg13cmos5l_nor2_1 " + cells[at + len("sg13cmos5l_nand2_1"):]),
       proof(f"line {spot} of our Hardcaml, {change(lines[spot], roll)[0]}", pathlib.Path(twin), "\n".join([*lines[:spot], change(lines[spot], roll)[1], *lines[spot + 1:]]))]
good = proof("as it is", RULES, rules)
print(f"{len(bad) - sum(bad)} of {len(bad)} faults fail, and without one it {'passes' if good else 'fails'}")
sys.exit(any(bad) or not good)
