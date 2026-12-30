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


# ---- from one description to another ----
class Pair:
    """a true and a learned description of one line, with clocks of both strangers"""

    def __init__(self, true, learned, scale=1.0):
        self.true, self.learned, self.scale = true, learned, scale
        if true.wires != learned.wires:
            raise Wrong("other wires")
        if true.rest != learned.rest or (true.code == "clock") != (learned.code == "clock"):
            raise Wrong("another code")
        if true.code == "clock" and true.kind != learned.kind:
            raise Wrong("another edge")
        if bool(true.reply) != bool(learned.reply):
            raise Wrong("an answer is there in one description only")
        self.clocked, self.shared = true.code == "clock", "back" not in true.wires

    def heard(self, ask, say):
        """what a learned description reads in a request and its answer, both as bits of a true one"""
        t, s = self.true, self.learned
        if self.clocked:
            ask, say = self.cut(ask, say)
            v = decode(s, s.send, ask)
            return v, decode(s, s.reply, say, v) if s.reply else None
        v = decode(s, s.send, Stream(s, runs(t, ask, self.scale)))
        return v, decode(s, s.reply, Stream(s, runs(t, say, 2 - self.scale)), v) if s.reply else None

    def asked(self, v):
        """what a true device reads in a request with these learned values"""
        t, s = self.true, self.learned
        row = encode(s, s.send, v)
        if self.clocked:
            return decode(t, t.send, self.back(row, v))
        return decode(t, t.send, Stream(t, runs(s, row)))

    # ---- clocks of one exchange have no pause where a request ends ----
    def held(self, row):
        """level of a wire behind a request"""
        return "1" if self.shared else row[-1]

    def size(self, sheet, v):
        par = sheet.parity is not None
        return sum(((f.bits if f.name else sheet.check.bits) + par) * times(f, v) for f in sheet.reply)

    def cut(self, ask, say):
        t, s = self.true, self.learned
        if not t.reply:
            return ask, say
        rest = t.after[0] + len(say)
        out, back = ask + self.held(ask) * rest, "1" * (len(ask) + t.after[0]) + say
        line = ask + "1" * t.after[0] + say
        for n in range(1, len(out) + 1):
            row = line if self.shared else out
            try:
                v = decode(s, s.send, row[:n])
            except Wrong:
                continue
            m = n + s.after[0]
            if m + self.size(s, v) != len(out):
                continue
            quiet = line[n:m] if self.shared else back[:m]
            if "0" not in quiet and (self.shared or len(set(out[n - 1:])) == 1):
                return row[:n], (line if self.shared else back)[m:]
        raise Wrong("no place where a request ends")

    def back(self, row, v):
        t, s = self.true, self.learned
        if not s.reply:
            return row
        long = len(row) + s.after[0] + self.size(s, v)
        out = row + self.held(row) * (long - len(row))
        for n in range(1, long + 1):
            try:
                w = decode(t, t.send, out[:n])
            except Wrong:
                continue
            if n + t.after[0] + self.size(t, w) == long:
                return out[:n]
        raise Wrong("no place where a request ends")
