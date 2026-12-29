#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""changes one symbol of rtl at a time and checks that some test fails

python3 mutants.py list    # prints every change
python3 mutants.py 3 80 quick alike.txt    # part 3 of 80, without changes that list says make no difference
python3 mutants.py 3 80 slow quick.txt proof.txt    # slower tests, on changes these lists say were missed
python3 mutants.py tape.v:84 host.v:94 test_reset    # these tests, on all changes in these lines
python3 mutants.py count alike.txt quick.txt proof.txt unused.txt slow.txt    # how each change ended
"""

import collections
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "src"
FILES = "thread core family alu wires host tape mem top".split()
# quickest first, then slower ones on what gets past these, and a change that gets past all counts as missed
TESTS = ["mutant:questions", "test", "mutant:programs", "test_stuff", "test_take", "test_spi", "test_jtag",
         "test_stream", "test_tape", "test_fair", "test_reset"]
SLOWER = ["mutant:questions", "mutant:orders", "test_host", "test_host_random", "test_crc", "test_fuzz_guess", "test_fuzz_idle",
          "test_fuzz", "test_pads", "test_idle", "test_isolation", "test_i2c_bus", "test_oracle"]
LIMIT = {}          # seconds for each test, from a run on rtl as it is
# nobody can notice these, as formal/alike.py, unused.py and after.py prove, or no chip comes out
SAME = "alike", "unused", "alike after reset", "no build"

SWAP = {"&": "|", "|": "&", "^": "|", "==": "!=", "!=": "==", "+": "-", "-": "+", "<": "<=", ">": ">=",
        ">=": ">", "<=": "<", "<<": ">>", ">>": "<<", "&&": "||", "||": "&&", "~": "", "!": ""}
TOKEN = re.compile(r"\d+'[sS]?[bdhBDH][0-9a-fA-F_xXzZ?]+|[-+]:|<<<|>>>|[&|=!<>]{2}|<=|>=|[-&|^+<>~!?:()\[\]{};]|[\w$`.\\]+")
SKIP = re.compile(r"^\s*(parameter|localparam|genvar|generate|endgenerate|input|output|integer|module|initial|for\b|`)")


def blank(m):
    return re.sub(r"[^\n]", " ", m[0])


def bump(text):
    """another constant of same width"""
    width, kind, digits = re.fullmatch(r"(\d+)'[sS]?([bdhBDH])(\w+)", text).groups()
    base = {"b": 2, "d": 10, "h": 16}[kind.lower()]
    try:
        v = int(digits, base)
    except ValueError:
        return None
    return f"{width}'d{(v + 1) % (1 << int(width))}"


def closing(text, i):
    depth = 0
    for j in range(i, len(text)):
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        if depth == 0:
            return j


def sites(name):
    """yields line number, what changes, start, end and new text"""
    text = (SRC / f"{name}.v").read_text()
    text = re.sub(r"//[^\n]*|/\*.*?\*/|`ifdef FORMAL.*?`endif", blank, text, flags=re.S)
    for m in re.finditer(r"^.*$", text, flags=re.M):
        if SKIP.match(m[0]) or not m[0].strip():
            continue
        line, base = text.count("\n", 0, m.start()) + 1, m.start()
        body = re.sub(r"^(\s*(?:wire|reg)\s*(?:signed\s*)?)(\[[^]]*\])", blank, m[0])
        depth = square = 0
        for t in TOKEN.finditer(body):
            w, a, b = t[0], base + t.start(), base + t.end()
            depth += {"(": 1, ")": -1}.get(w, 0)
            square += {"[": 1, "]": -1}.get(w, 0)
            if "'" in w:
                new = bump(w)
                if new:
                    yield line, f"{w} to {new}", a, b, new
            elif w in SWAP and not (w == "<=" and depth <= 0):
                yield line, f"{w} to {SWAP[w] or 'nothing'}", a, b, SWAP[w]
            elif w == "if":
                i = text.index("(", b)
                j = closing(text, i)
                yield line, "if to if not", i, j + 1, f"(!{text[i:j + 1]})"
        # leave out one assignment that sits alone on its line
        m2 = re.search(r"(?<![\w\])])(\{[^{}]*\}|[a-z]\w*(?:\[[^]]*\])*)\s*<=\s*[^;]*;\s*$", body)
        if m2 and body.count(";") == 1:
            yield line, f"no {body[m2.start():m2.end()].strip()[:40]}", base + m2.start(), base + m2.end(), ";"


def every():
    """first row changes nothing, and one change found again on one line gets a number"""
    rows, seen = [("thread", 1, "no change", 0, 0, "")] + [(name, *s) for name in FILES for s in sites(name)], collections.Counter()
    for i, (name, line, what, *spot) in enumerate(rows):
        seen[name, line, what] += 1
        if (n := seen[name, line, what]) > 1:
            rows[i] = name, line, f"{what}, {n}", *spot
    return rows


def run(tmp, test, log=subprocess.DEVNULL):
    """passed, failed, slow, or stopped, which is a simulation that ended without a result"""
    module, _, case = test.partition(":")
    env = dict(os.environ, COCOTB_TEST_MODULES=module)
    if case:
        env["COCOTB_TEST_FILTER"] = f"'{case}$$'"  # for make, then sh
    results = f"{tmp}/results.xml"
    pathlib.Path(results).unlink(missing_ok=True)
    p = subprocess.Popen(["make", f"SRC_DIR={tmp}/src", f"SIM_BUILD={tmp}/build",
                          f"COCOTB_RESULTS_FILE={results}"], cwd=HERE, env=env, start_new_session=True,
                         stdout=log, stderr=log)
    try:
        p.wait(LIMIT.get(test, 1800))
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)    # make, its shells and vvp
        p.wait()
        return "slow"
    if not pathlib.Path(results).exists():
        return "stopped" if list(pathlib.Path(tmp, "build").glob("*.vvp")) else "no build"
    xml = pathlib.Path(results).read_text()
    return "failed" if "<failure" in xml or "<error" in xml or "<testcase" not in xml else "passed"


def healthy(test):
    """a change may stop a chip for good, so tests get three times what they need without one"""
    began = time.time()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, open(f"{tmp}/log", "w+") as log:
        shutil.copytree(SRC, f"{tmp}/src")
        got = run(tmp, test, log)
        if got != "passed":
            log.seek(0)
            print("".join(log.readlines()[-60:]), flush=True)
    LIMIT[test] = 3 * (time.time() - began) + 60
    print(f"HEALTHY {test} {got}, limit {LIMIT[test]:.0f} s", flush=True)
    return got == "passed"


def planted(folder, site):
    """a copy of rtl with one change in it"""
    name, _, _, a, b, new = site
    shutil.copytree(SRC, f"{folder}/src")
    path = pathlib.Path(folder, "src", f"{name}.v")
    text = path.read_text()
    path.write_text(text[:a] + new + text[b:])


def hunt(site):
    name, line, what, *_ = site
    began = time.time()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        planted(tmp, site)
        by = "missed"
        for test in TESTS:
            got = run(tmp, test)
            if got == "no build":
                by = "no build"
                break
            if got != "passed":
                by = test if got == "failed" else f"{test} {got}"
                break
    return f"MUTANT {name}.v:{line}\t{what}\t{by}\t{time.time() - began:.0f} s"


def ends(files):
    """how each change ended, and what ran last counts, but a missed test takes no proof back, and a proof which failed says nothing"""
    how = {}
    for row in (line for file in files for line in open(file)):
        if row.count("\t") == 3:
            place, what, end, _ = row.split("\t")
            key = place.split()[1], what
            if end.startswith("stopped") or place.startswith("AFTER") and end not in SAME:
                end = "missed"
            if end != "missed" or how.get(key) not in SAME:
                how[key] = end
    return how


def count(files):
    """prints changes of each file by how these ended, then what no test found, and stops if some never ran"""
    how, todo, tests, left = ends(files), every(), collections.Counter(), []
    total = {name: collections.Counter() for name in FILES}
    for name, line, what, *_ in todo[1:]:
        end = how.get((f"{name}.v:{line}", what), "no result")
        if end.startswith(("test", "mutant", "proof")):
            tests[end.partition(",")[0]] += 1
            end = "caught"
        elif end not in (*SAME, "missed"):
            end = "never ran"
        total[name][end] += 1
        if end in ("missed", "never ran"):
            left.append(f"{end}\t{name}.v:{line}\t{what}")
    for name, n in [*total.items(), ("all", sum(total.values(), collections.Counter()))]:
        print(f"{name:7} {n.total() - n['no build']:5} changes, {n['caught']:5} caught, {n['alike']:4} make no difference, {n['alike after reset']:4} none after a reset, {n['unused']:4} only reach unused registers, {n['missed']:4} missed, {n['never ran']} never ran")
    print("\n".join(f"{n:5} {test}" for test, n in tests.most_common()), "\n".join(left), sep="\n\n")
    return not any(n["never ran"] for n in total.values()) and how.get(("thread.v:1", "no change")) == "alike"


if __name__ == "__main__":
    if sys.argv[1:2] == ["count"]:
        sys.exit(not count(sys.argv[2:]))
    todo = every()
    if sys.argv[1:] == ["list"]:
        for s in todo:
            print(f"{s[0]}.v:{s[1]} {s[2]}")
        sys.exit()
    if lines := {w for w in sys.argv[1:] if ".v:" in w}:
        part, parts = 0, 1
        TESTS[:] = [w for w in sys.argv[1:] if w not in lines]
        todo = [s for s in todo[1:] if f"{s[0]}.v:{s[1]}" in lines]
    else:
        part, parts, how = int(sys.argv[1]), int(sys.argv[2]), ends(sys.argv[4:])
        if sys.argv[3] == "slow":
            TESTS[:] = SLOWER
            todo = [s for s in todo if how.get((f"{s[0]}.v:{s[1]}", s[2])) == "missed"]
        else:
            todo = [s for s in todo if how.get((f"{s[0]}.v:{s[1]}", s[2])) != "alike"]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        if not all(list(pool.map(healthy, TESTS))):
            sys.exit("a test fails on rtl as it is, so fix that first")
        for row in pool.map(hunt, todo[part::parts]):
            print(row, flush=True)
