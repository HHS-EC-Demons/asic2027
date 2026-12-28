# SPDX-License-Identifier: Apache-2.0
"""turns a finished bitstream back into a circuit, so our checks run on what a board really gets

usage readback.py database part board.bit board.xdc pads.h out.v

every bit is looked up in prjxray's database, wires are followed from tile to tile, and a simulator gets
tables, flip-flops and memories exactly as these bits set them, with no help from a netlist or a placer
"""

import csv
import functools
import json
import os
import re
import struct
import sys

WIDE = 96           # ports pad_in, pad_out and pad_t, same as in pads.py
WORDS = 101         # of a frame
FOUR = "ABCD"
MODELS = {"SLICEL": "slice", "SLICEM": "slice", "ILOGICE3": "input", "OLOGICE3": "output", "PLLE2_ADV": "pll",
          "IOB33": "pad", "IOB33S": "pad", "IOB33M": "pad"}


class Fault(Exception):
    """these bits do not make a circuit this script knows"""


def need(ok, *words):
    if not ok:
        raise Fault(" ".join(str(w) for w in words))


# ---------------------------------------------------------------- bits of a file

def frames(path, part):
    """words of each frame, by address, in same order a chip takes them"""
    order = []
    for half, rows in part["global_clock_regions"].items():
        for row, r in rows["rows"].items():
            for bus, b in r["configuration_buses"].items():
                kind = {"CLB_IO_CLK": 0, "BLOCK_RAM": 1}[bus]
                for column, c in b["configuration_columns"].items():
                    base = kind << 23 | (half == "bottom") << 22 | int(row) << 17 | int(column) << 7
                    order += [base + minor for minor in range(c["frame_count"])]
    order.sort()
    place = {a: i for i, a in enumerate(order)}
    with open(path, "rb") as f:
        data = f.read()
    start = data.index(b"\xaa\x99\x55\x66") + 4
    count = (len(data) - start) // 4
    words = struct.unpack_from(f">{count}I", data, start)
    out, at, reg, far = {}, 0, 0, 0
    while at < count:
        w = words[at]
        at += 1
        if w >> 29 == 1:
            reg, n = w >> 13 & 31, w & 0x7FF
        elif w >> 29 == 2:
            n = w & 0x7FFFFFF
        else:
            continue
        if w >> 27 & 3 != 2 or not n:
            continue
        body = words[at:at + n]
        at += n
        if reg == 1:
            far = body[0]
        elif reg == 12:
            need(body[0] == part["idcode"], "bitstream is for id", hex(body[0]))
        elif reg == 2:
            i, j = place[far], 0
            while j < n and i < len(order):
                out[order[i]] = body[j:j + WORDS]
                j += WORDS
                if i + 1 < len(order) and order[i + 1] >> 17 != order[i] >> 17:
                    j += 2 * WORDS      # two empty frames end each row
                i += 1
    need(len(out) == len(order), f"{len(out)} of {len(order)} frames")
    return out
