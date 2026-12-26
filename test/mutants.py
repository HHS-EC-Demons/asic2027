#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""changes one symbol of rtl at a time and checks that some test fails

python3 mutants.py 3 80    # runs part 3 of 80
python3 mutants.py list    # prints every change
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "src"
FILES = "thread core family alu wires host tape mem top".split()
# quickest first, a change that gets past all of these counts as missed
TESTS = ["mutant:questions", "test", "mutant:programs", "test_stuff", "test_take", "test_spi", "test_jtag",
         "test_stream", "test_tape"]
LIMIT = 400         # seconds for one test, a change may also stop a chip for good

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
    """first row changes nothing, so that one has to be missed"""
    return [("thread", 1, "no change", 0, 0, "")] + [(name, *s) for name in FILES for s in sites(name)]


def run(tmp, test):
    module, _, case = test.partition(":")
    env = dict(os.environ, COCOTB_TEST_MODULES=module)
    if case:
        env["COCOTB_TEST_FILTER"] = f"'{case}$$'"  # for make, then sh
    results = f"{tmp}/results.xml"
    pathlib.Path(results).unlink(missing_ok=True)
    try:
        subprocess.run(["make", f"SRC_DIR={tmp}/src", f"SIM_BUILD={tmp}/build",
                        f"COCOTB_RESULTS_FILE={results}"], cwd=HERE, env=env, capture_output=True,
                       timeout=LIMIT)
    except subprocess.TimeoutExpired:
        subprocess.run(["pkill", "-f", f"{tmp}/build"])
        return "stopped"
    if not pathlib.Path(results).exists():
        return "stopped" if list(pathlib.Path(tmp, "build").glob("*.vvp")) else "no build"
    xml = pathlib.Path(results).read_text()
    return "failed" if "<failure" in xml or "<error" in xml or "<testcase" not in xml else "passed"


def hunt(site):
    name, line, what, a, b, new = site
    began = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(SRC, f"{tmp}/src")
        path = pathlib.Path(tmp, "src", f"{name}.v")
        text = path.read_text()
        path.write_text(text[:a] + new + text[b:])
        by = "missed"
        for test in TESTS:
            got = run(tmp, test)
            if got == "no build":
                by = "no build"
                break
            if got != "passed":
                by = test
                break
    return f"MUTANT {name}.v:{line} | {what} | {by} | {time.time() - began:.0f} s"


if __name__ == "__main__":
    todo = every()
    if sys.argv[1:] == ["list"]:
        for s in todo:
            print(f"{s[0]}.v:{s[1]} {s[2]}")
        sys.exit()
    part, parts = map(int, sys.argv[1:3])
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for row in pool.map(hunt, todo[part::parts]):
            print(row, flush=True)
