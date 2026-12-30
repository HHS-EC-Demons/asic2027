#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""joins programs into one chip, moves each to wires, queues and words of its own, and stops if two clash

python3 tools/join.py programs/eight.txt              # what each program takes
python3 tools/join.py programs/eight.txt eight.hex    # also words for a host, as asm.py writes, then each start as >00a
"""

import os
import re
import sys

import asm

PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "programs")
WIRES = [f"uio{i}" for i in range(8)] + [f"ui{i}" for i in range(5)] + [f"uo{i}" for i in range(6)]
NETS = [f"net{i}" for i in range(4)]
# lines which count pins by number, so a new name for a wire cannot move these
READS = re.compile(r"\b(?!bset|bclr|beq|bne|blt|bge)[a-z]+ +\w+, *(?:\w+, *)?pins\b|\b(?:bset|bclr|beq|bne|blt|bge|claim) +pins\b")
SETS = re.compile(r"\b(?:mov|ld|add|sub|and|or|xor|shl|shr|rev) +pins,")


def rewire(text, swaps):
    """swap wire names, or queues when keys are numbers"""
    text = re.sub(r"\b(push |pull \w+, )(\d+)\b", lambda m: f"{m[1]}{swaps.get(int(m[2]), m[2])}", text)
    words = "|".join(k for k in swaps if isinstance(k, str))
    return re.sub(rf"\b({words})\b", lambda m: swaps[m[0]], text) if words else text


def plan(text):
    """a program in each line, then what to change in it, such as uio0=uo3 queue0=2 BOX=70"""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        name, *changes = line.split("#")[0].split() or [""]
        swaps, own = {}, {}
        for change in changes:
            k, _, v = change.partition("=")
            if k in WIRES + NETS and v in WIRES + NETS:
                swaps[k] = v
            elif re.fullmatch("queue[0-7]", k) and re.fullmatch("[0-7]", v):
                swaps[int(k[5:])] = int(v)
            elif re.fullmatch(r"[A-Z]\w*", k) and v.isdigit():
                own[k] = int(v)
            else:
                raise asm.AsmError(f"line {no}, cannot read {change}, write a change such as uio0=uo3, queue0=2 or BOX=70")
        if name:
            out.append((name, swaps, own))
    return out


def place(parts, defs=None):
    """each program with its first address and its text, one behind another"""
    at, out = 0, []
    for name, swaps, own in parts:
        path = os.path.join(PROGRAMS, name + ".s")
        if not os.path.exists(path):
            raise asm.AsmError(f"programs holds no {name}.s, write a name of a file there")
        with open(path) as f:
            text = f.read()
        plain = re.sub("#.*", "", text)
        if (READS.search(plain) or SETS.search(plain)) and any(k in WIRES and k != v for k, v in swaps.items()):
            raise asm.AsmError(f"{name} counts its pins by number, so its wires have to stay, move another program")
        text = rewire(text, swaps)
        out.append((at, asm.assemble(text, name, {**(defs or {}), **own}, at), text))
        at += len(out[-1][1].code)
    return out
