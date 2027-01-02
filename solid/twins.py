"""our Hardcaml against gates of a finished layout, which has to pass, and with faults in a rule, a gate or our Hardcaml

a changed line of our Hardcaml has to fail here exactly if our source notices it too, which twin_faults.py finds out

twins.py TWIN.v GATES.v CELLS.lib COUNT LINE...
"""

import json
import multiprocessing.pool
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, "formal")
import twin_faults  # noqa: E402

twin, gates, lib = (str(pathlib.Path(p).resolve()) for p in sys.argv[1:4])
count, also = int(sys.argv[4]), [int(n) for n in sys.argv[5:]]
JUDGE = "import json, sys; sys.path.insert(0, 'formal'); import twin_faults; print(json.dumps(twin_faults.judge(*json.loads(sys.stdin.read()))))"


def proof(changed):
    """whether gates equal our Hardcaml with some files changed, and why not"""
    with tempfile.TemporaryDirectory() as here:
        for path in pathlib.Path().iterdir():  # other folders hold modules a proof imports
            if path.name == "formal":
                shutil.copytree(path, f"{here}/{path}")
            elif not path.name.startswith(".") and path.name not in ("made", "twin"):
                pathlib.Path(here, path).symlink_to(path.resolve())
        shutil.copy(twin, f"{here}/twin.v")
        shutil.copy(gates, f"{here}/gates.v")
        for path, text in changed.items():
            pathlib.Path(here, path).write_text(text)
        run = subprocess.run([sys.executable, "formal/twin.py", "src", "twin.v", "gates.v", lib], cwd=here, capture_output=True, text=True)
    said = re.findall(r"^(?:PROVED|FAIL|one wrong|\w*Error).*", run.stdout + run.stderr, re.M)
    return run.returncode == 0, " / ".join(line[:300] for line in said[-3:])


def one(fault):
    kind, name, changed, line = fault
    source = ("", "")
    if kind == "line":
        words = json.dumps([str(pathlib.Path("src").resolve()), twin, *line])
        source = json.loads(subprocess.run([sys.executable, "-c", JUDGE], input=words, check=True, stdout=subprocess.PIPE, text=True).stdout.splitlines()[-1])
    good, why = proof(changed)
    return kind, name, source, good, why


def swap(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def main():
    rules, cells = pathlib.Path("formal/sooner.v").read_text(), pathlib.Path(gates).read_text()
    lines = pathlib.Path(twin).read_text().split("\n")
    at = random.Random(5).choice([m.start() for m in re.finditer(r"sg13cmos5l_nand2_1\b", cells)])
    faults = [
        ("none", "nothing changed", {}, None),
        ("fault", "a rule, a spawn needs no more slots", {"formal/sooner.v": swap(rules, "assign x_more = y_fork | y_spawn;", "assign x_more = y_fork;")}, None),
        ("fault", "a rule, another count after reset", {"formal/sooner.v": swap(rules, "x_insn[4:0] : 5'd2", "x_insn[4:0] : 5'd3")}, None),
        ("fault", f"a gate at {at} turns from nand to nor", {"gates.v": cells[:at] + "sg13cmos5l_nor2_1 " + cells[at + len("sg13cmos5l_nand2_1"):]}, None)]
    picked = [("", n, *twin_faults.change(lines[n], random.Random(5))) for n in also] + list(twin_faults.choose(lines, count, random.Random(5)))
    for module, n, what, line in picked:
        faults.append(("line", f"{module} line {n + 1}, {what}, {lines[n].strip()[:90]}", {"twin.v": "\n".join([*lines[:n], line, *lines[n + 1:]])}, (n, line)))
    wrong = 0
    with multiprocessing.pool.ThreadPool(3) as pool:
        for kind, name, (source, why), good, said in pool.imap(one, faults):
            right = good == (source != "caught") if kind == "line" else good == (kind == "none")
            wrong += not right
            print(f"{'ok   ' if right else 'WRONG'} {name}\n      gates {'pass' if good else 'fail'}, {said}", *([f"\n      our source {source}, {why[:300]}"] if kind == "line" else []), flush=True)
    print(f"{len(faults) - wrong} of {len(faults)} end as they have to")
    sys.exit(wrong > 0)


if __name__ == "__main__":
    main()
