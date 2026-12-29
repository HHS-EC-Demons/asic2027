#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""makes demoboard/build, all files a Tiny Tapeout demo board needs to check our chip

python3 demoboard/pack.py
"""

import json
import pathlib
import random
import shutil
import sys
from array import array

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path += [str(ROOT / folder) for folder in ("tools", "signals", "board")]

import asm  # noqa: E402
import cases  # noqa: E402
import checks  # noqa: E402
import readers  # noqa: E402

KINDS = ["uart", "spi", "i2c", "usb", "eth", "jtag", "swd", "ps2", "can"]
MOST, LONGEST = 6000, 30        # changes and ms of one hidden device
OTHER = {("uart", 1): 742, ("uart", 2): 750, ("eth", 3): 740, ("swd", 3): 740}  # these get a name in so short a time


def outputs():
    """a program which goes one step on for each word in queue 0, through all outputs and then through inputs"""
    text = ""
    for name in [f"uo{i}" for i in range(6)] + [f"uio{i}" for i in range(8)]:
        for level in ("low", "high", "off")[:2 if name[1] == "o" else 3]:
            text += f"        pull x, 0\n        pin {name}, {level}\n"
    return text + "look:   pull x, 0\n        mov x, pins\n        push 1, x\n        jmp look\n"


def numbers(rnd, shift):
    """a program whose words hold random numbers, and what it says, with shift 1 all numbers move on by a word"""
    said, text = [0] * shift, "        push 1, zero\n" * shift
    for _ in range(255):
        said.append(rnd.randrange(65536))
        reg = rnd.choice("xyzpq")
        text += f"        mov {reg}, {said[-1]}\n        push 1, {reg}\n"
    return text + "        halt\n", said


def packed(text, name):
    prog = asm.assemble(text, name)
    data = [[at, [prog.data[at]]] for at in sorted(prog.data)]
    for i in reversed(range(1, len(data))):         # words side by side go in one frame
        if data[i][0] == data[i - 1][0] + len(data[i - 1][1]):
            data[i - 1][1] += data.pop(i)[1]
    return {"code": "".join(f"{w & 0xFFFF:04x}{w >> 16:04x}" for w in prog.code), "data": data}
