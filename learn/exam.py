#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""an exam for a learned description, our chip takes one side and a model of a true protocol takes another

values are drawn from all a true description allows, also if nobody has heard these
a learned description may cut a frame into other fields, so each frame goes from true values to bits to learned values,
and a frame which has no place in both is a mistake of a learned description without any run
"""

import random

from bits import CLK, Stream, Wrong, answer, decode, encode, follows, runs, shapes, times, unit
from sheet import Sheet

ROLES = "controller", "device"
GOOD, BROKEN, OTHER, SILENT = range(4)      # as in invented/bench.cpp
SPARE = 0.25                                # bits a pause may be shorter


# ---- what a host sees ----
def words(fields, v):
    """values as words of 16 bits, a host gets no constants"""
    out = []
    for f in fields:
        if f.name and (f.times or f.value is None):
            for x in v[f.name]:
                out += [x & 0xFFFF] + [x >> 16] * (f.bits > 16)
    return out


def counts(sheet):
    return {f.times[0] for f in sheet.send + sheet.reply if f.times}


def draw(sheet, turn, rnd):
    """values of a frame, fewest words first, then most, then any"""
    v = {}
    for f in sheet.send:
        if not f.name:
            continue
        if f.times:
            v[f.name] = [rnd.getrandbits(f.bits) for _ in range(times(f, v))]
        elif f.value is not None:
            v[f.name] = [f.value]
        elif f.name in counts(sheet) and turn < 2:
            v[f.name] = [(f.low, f.high)[turn]]
        else:
            v[f.name] = [rnd.randint(f.low, f.high)]
    return v


def kinds(sheet, role):
    """exchanges of an exam, a check has to notice one wrong bit, a device a wrong constant and a controller an answer which never comes"""
    judged = sheet.send if role == "device" else sheet.reply
    out = [GOOD] * 4
    if judged and (sheet.parity is not None or any(not f.name for f in judged)):
        out += [BROKEN, GOOD]
    if any(f.name and not f.times and f.value is not None for f in sheet.send) if role == "device" else sheet.reply:
        out += [OTHER if role == "device" else SILENT, GOOD]
    return out
