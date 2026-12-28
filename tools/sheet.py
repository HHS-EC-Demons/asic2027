#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""reads a short description of a wire protocol, docs/describe.md tells what each line means"""

import re

KEYS = {"wires", "code", "rate", "rest", "order", "lead", "parity", "stuff", "select", "send", "reply", "check", "gap"}
WIRES = {"select", "clock", "data", "back"}
KINDS = {"clock": ("first", "second"), "flip": ("0", "1"), "manchester": ("rise", "fall"), "biphase": ("0", "1")}


class Mistake(Exception):
    """a description we cannot read"""


class Field:
    """one item of a frame, a number, or as many words as `times` says"""

    def __init__(self, name, bits):
        self.name, self.bits = name, bits
        self.value = None               # a constant
        self.low, self.high = 0, (1 << bits) - 1
        self.times = None               # a count and what to add, or (None, words)
        self.expr = None                # what a device answers

    @property
    def mask(self):
        return (1 << self.bits) - 1


class Check:
    """a crc, sum or xor over all fields of a frame before it"""

    def __init__(self, words):
        self.kind = words[0]
        self.bits = number(words[1] if len(words) > 1 else "")
        self.poly = self.init = self.xor = 0
        self.refin = self.refout = self.negate = False
        rest = iter(words[2:])
        for w in rest:
            if w in ("poly", "init", "xor"):
                setattr(self, w, number(next(rest, "")))
            elif w in ("refin", "refout", "negate"):
                setattr(self, w, True)
            else:
                raise Mistake(f"check does not know {w}, use poly, init, refin, refout, negate or xor")
        if self.kind not in ("crc", "sum", "xor"):
            raise Mistake(f"check {self.kind} is unknown, use crc, sum or xor")
        if not (3 if self.kind == "crc" else 1) <= self.bits <= 16:
            raise Mistake(f"check has {self.bits} bits, use 3 to 16 for a crc and 1 to 16 for others")
        if self.kind == "crc" and not self.poly & 1:
            raise Mistake("a crc needs a poly with its lowest bit set")

    @property
    def mask(self):
        return (1 << self.bits) - 1

    def start(self):
        """state as our chip holds it, a crc with its highest power in bit 0"""
        return flip(self.init, self.bits) if self.kind == "crc" else self.init

    def step(self, state, value, bits):
        if self.kind == "crc":
            poly = flip(self.poly, self.bits)
            for i in range(bits):
                bit = value >> (i if self.refin else bits - 1 - i) & 1
                state = state >> 1 ^ (poly if (state ^ bit) & 1 else 0)
            return state
        for at in range(0, bits, self.bits):
            part = value >> at & self.mask
            state = state + part & 0xFFFF if self.kind == "sum" else state ^ part
        return state

    def end(self, state):
        if self.kind == "crc" and not self.refout:
            state = flip(state, self.bits)
        if self.negate:
            state = -state
        return (state ^ self.xor) & self.mask


def flip(v, bits):
    return sum((v >> i & 1) << (bits - 1 - i) for i in range(bits))


def number(text):
    try:
        return int(text, 0)
    except ValueError:
        raise Mistake(f"{text or 'nothing'} is no number") from None


def terms(text, names):
    """splits a sum such as status+1 or memory[place]^0x55"""
    out = []
    op = "+"
    for t in re.findall(r"memory\[[^]]*\]|\w+|\S", text):
        if t in "+-^":
            op = t
            continue
        if t[0].isdigit():
            term = number(t)
        elif t.startswith("memory["):
            term = ("memory", terms(t[7:-1], names))
        elif t in names:
            term = ("field", t)
        else:
            raise Mistake(f"{t} is no field of send")
        out.append((op, term))
    if not out:
        raise Mistake("nothing stands after =")
    return out


def names_in(expr):
    """fields an answer depends on"""
    out = set()
    for _, term in expr:
        if isinstance(term, tuple):
            out |= names_in(term[1]) if term[0] == "memory" else {term[1]}
    return out
