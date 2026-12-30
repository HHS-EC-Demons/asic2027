#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns a 10BASE-T port by Nicolas Pouillon from VHDL into one Verilog file, needs ghdl

verilog.py <checkout of nipo/nsl> <out.v>
"""

import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
# parts whose logic we need, while all others only hold types for these
WHOLE = "nsl_clocking.intradomain", "nsl_clocking.async", "nsl_line_coding.manchester", "nsl_8023.mau_10baset"
# files which a makefile there chooses by tool
CHOSEN = {"nsl_simulation.control": "control_generic.vhd", "nsl_hwconfig.memory_config": "memory_config_none.vhd"}


def sources(lib, name, seen):
    """files of a part behind files of all it leans on"""
    if name in seen:
        return
    seen.add(name)
    folder = lib / name.replace(".", "/")
    make = (folder / "Makefile").read_text()
    for other in re.findall(r"^deps\s*\+=\s*(\S+)", make, re.M):
        yield from sources(lib, other, seen)
    files = re.findall(r"^vhdl-sources\s*\+=\s*([\w.-]+\.vhd)", make, re.M)
    keep = [f for f in files if name in WHOLE or f.endswith(".pkg.vhd") and f != "bool.pkg.vhd"]
    for file in filter(None, [*keep, CHOSEN.get(name)]):
        yield name.split(".")[0], folder / file


def ghdl(act, *words, **more):
    return subprocess.run(["ghdl", act, "--std=93c", "--syn-binding", "--workdir=obj", "-Pobj", "-Wno-hide", *map(str, words)], check=True, **more)


def tidy(text):
    """ghdl names a wire behind a part tx with a port sfd_o just like a port tx_sfd_o of our module, and both are one wire"""
    out, names, twice, loops = [], set(), [], []
    for line in text.splitlines():
        if re.match(r"\s*module\b", line):
            names = set()
        if m := re.match(r"\s*\(?\s*(?:input|output|inout|wire|reg)\b\s*(?:wire|reg)?\s*(?:\[[^]]*\]\s*)?(\w+)", line):
            if m[1] in names:
                twice.append(m[1])
                continue
            names.add(m[1])
        if (m := re.match(r"\s*assign (\w+) = (\w+);", line)) and m[1] == m[2]:
            loops.append(m[1])
            continue
        out.append(line)
    assert sorted(twice) == sorted(loops), f"{twice} are there twice, but {loops} drive themselves"
    return "\n".join(['`begin_keywords "1364-2001"', *out, "`end_keywords", ""])


def main(core, out):
    pathlib.Path("obj").mkdir(exist_ok=True)
    for lib, file in sources(pathlib.Path(core) / "lib", "nsl_8023.mau_10baset", set()):
        ghdl("-a", f"--work={lib}", file)
    ghdl("-a", HERE / "port.vhd")
    text = ghdl("--synth", "--out=verilog", "eth_port", stdout=subprocess.PIPE, text=True).stdout
    pathlib.Path(out).write_text(tidy(text))


if __name__ == "__main__":
    main(*sys.argv[1:])
