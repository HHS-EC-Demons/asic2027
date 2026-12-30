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
    """ghdl gives a wire behind a part tx with a port sfd_o the same name as a port tx_sfd_o of our module, so this wire gets another one"""
    out = []
    for module in re.split(r"(?m)^(?=module\b)", text):
        names = re.findall(r"(?m)^\s*\(?\s*(?:input|output|inout|wire|reg)\b\s*(?:wire|reg)?\s*(?:\[[^]]*\]\s*)?(\w+)", module)
        for name in {n for n in names if names.count(n) > 1}:
            head, body = re.split(r"(?<=\);)\n", module, maxsplit=1)
            # a port of this kind is only written, by an assign of its own, and all else means a wire
            body = re.sub(rf"(?<![\w.])(?<!assign ){name}\b", name + "_inside", body)
            if not re.search(rf"(?m)^\s*assign {name}\b", body):
                body = body.replace("endmodule", f"  assign {name} = {name}_inside;\nendmodule")
            print(*[line for line in (head + "\n" + body).splitlines() if re.search(rf"\b{name}(_inside)?\b", line)], sep="\n")
            module = head + "\n" + body
        # ghdl lets an assert look at any moment, also while levels of one instant still settle, so here each looks at a falling clock
        if re.search(r"\binput\s+clock_i\b", module):
            module, n = re.subn(r"always @\*(?=\s+if \(!\w+\)\s+\$fatal)", "always @(negedge clock_i)", module)
            if n:
                print(n, "asserts of", module.split()[1], "look at a falling clock")
        out.append(module)
    return "`begin_keywords \"1364-2001\"\n" + "".join(out) + "`end_keywords\n"


def main(core, out):
    pathlib.Path("obj").mkdir(exist_ok=True)
    for lib, file in sources(pathlib.Path(core) / "lib", "nsl_8023.mau_10baset", set()):
        ghdl("-a", f"--work={lib}", file)
    ghdl("-a", HERE / "port.vhd")
    text = ghdl("--synth", "--out=verilog", "eth_port", stdout=subprocess.PIPE, text=True).stdout
    pathlib.Path(out).write_text(tidy(text))


if __name__ == "__main__":
    main(*sys.argv[1:])
