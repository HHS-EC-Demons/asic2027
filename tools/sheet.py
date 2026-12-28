#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""reads a short description of a wire protocol, docs/describe.md tells what each line means"""

import re
from contextlib import contextmanager

# each line and most words it takes
KEYS = {"wires": 4, "code": 7, "rate": 2, "rest": 1, "order": 1, "lead": 64, "parity": 1, "stuff": 2,
        "select": 3, "send": 99, "reply": 99, "check": 12, "gap": 1}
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
        if self.kind not in ("crc", "sum", "xor"):
            raise Mistake(f"check {self.kind} is unknown, use crc, sum or xor")
        self.bits = number(words[1] if len(words) > 1 else "", 3 if self.kind == "crc" else 1, 16)
        self.poly = self.init = self.xor = 0
        self.refin = self.refout = self.negate = False
        rest = iter(words[2:])
        for w in rest:
            if w in ("poly", "init", "xor"):
                setattr(self, w, number(next(rest, ""), 0, self.mask))
            elif w in ("refin", "refout", "negate"):
                setattr(self, w, True)
            else:
                raise Mistake(f"check does not know {w}, use poly, init, refin, refout, negate or xor")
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


def number(text, low=0, high=(1 << 32) - 1):
    try:
        v = int(text, 0)
    except ValueError:
        raise Mistake(f"{text or 'nothing'} is no number") from None
    if not low <= v <= high:
        raise Mistake(f"{text} does not fit, use {low} to {high}")
    return v


def percent(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)%?", text)
    if not m or float(m[1]) > 20:
        raise Mistake(f"{text} is no clock error, use 0% to 20%")
    return float(m[1])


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


class Sheet:
    """a description, read and checked"""

    def __init__(self, text):
        said, at = {}, {}
        for no, line in enumerate(text.splitlines(), 1):
            words = line.split("#", 1)[0].split()
            if not words:
                continue
            if words[0] not in KEYS:
                raise Mistake(f"line {no} starts with {words[0]}, use one of {' '.join(sorted(KEYS))}")
            if words[0] in said:
                raise Mistake(f"line {no} says {words[0]} twice")
            if len(words) < 2:
                raise Mistake(f"line {no} says nothing after {words[0]}")
            if len(words) > KEYS[words[0]] + 1:
                raise Mistake(f"line {no} says too much after {words[0]}")
            said[words[0]], at[words[0]] = words[1:], no
        for k in ("wires", "code", "rate", "send"):
            if k not in said:
                raise Mistake(f"a description needs a line {k}")
        self.said, self.at = said, at
        self.wires = said["wires"]
        if len(set(self.wires)) != len(self.wires) or not set(self.wires) <= WIRES or "data" not in self.wires:
            raise Mistake("wires take data, and select, clock or back if there are any")
        self.code, *more = said["code"]
        self.read_code(more)
        if (self.code == "clock") != ("clock" in self.wires):
            raise Mistake("a clock wire goes with code clock and with no other")
        self.rate = number(said["rate"][0])
        self.error = float(said["rate"][1].rstrip("%")) / 100 if len(said["rate"]) > 1 else 0.01
        self.rest = said.get("rest", ["high"])[0] == "high"
        self.low_first = said.get("order", ["high"])[0] == "low"
        self.parity = {"even": 0, "odd": 1}[said["parity"][0]] if "parity" in said else None
        self.stuff = None
        if "stuff" in said:
            self.stuff = number(said["stuff"][0]), said["stuff"][1] if len(said["stuff"]) > 1 else ""
            if self.stuff[1] not in ("ones", "zeros", "equal") or self.stuff[0] < 2:
                raise Mistake("stuff needs a run of 2 or more and ones, zeros or equal")
        self.select = None
        if ("select" in said) != ("select" in self.wires):
            raise Mistake("a wire select and a line select go together")
        if "select" in said:
            w = said["select"] + ["1", "1"]
            self.select = (w[0] == "high", number(w[1]), number(w[2]))
        self.gap = number(said.get("gap", ["8"])[0])
        self.check = Check(said["check"]) if "check" in said else None
        self.lead = []
        if "lead" in said:
            words = said["lead"]
            self.lead = [number(w) for w in words] if self.code == "pulse" else [int(b, 2) for b in "".join(words)]
        self.check_lead()
        self.send = self.fields(said["send"], None)
        self.reply, self.after = [], (0, 0)
        if "reply" in said:
            words = said["reply"]
            if words[0] == "after" and len(words) > 2:
                a, _, b = words[1].partition("..")
                self.after = number(a), number(b or a)
                words = words[2:]
            else:
                raise Mistake("a reply starts with after and a time in bits, such as after 2..6")
            self.reply = self.fields(words, {f.name: f for f in self.send if f.name})
        if "back" in self.wires and not self.reply:
            raise Mistake("a wire back needs a line reply")

    @contextmanager
    def line(self, key):
        """words of one line, a mistake in there tells its number"""
        try:
            yield self.said.get(key)
        except Mistake as e:
            raise Mistake(f"line {self.at[key]}, {e}" if key in self.at else str(e)) from None

    def pick(self, key, *words):
        """a line of one word, a first one if it is left out"""
        with self.line(key) as w:
            if w and w[0] not in words:
                raise Mistake(f"{key} takes {' or '.join(words)}")
            return w[0] if w else words[0]

    def read_code(self, more):
        self.kind = more[0] if more else ""
        self.char, self.stop, self.pulse = 0, 1, None
        if self.code in KINDS:
            if self.kind not in KINDS[self.code]:
                raise Mistake(f"code {self.code} needs {' or '.join(KINDS[self.code])}")
        elif self.code == "uart":
            self.char = number(self.kind)
            if len(more) == 3 and more[1] == "stop":
                self.stop = number(more[2])
        elif self.code == "pulse":
            self.pulse = [number(w) for w in more if w != "stop"]
            self.stop = self.pulse.pop() if "stop" in more else 0
            if len(self.pulse) != 4 or min(self.pulse) < 1:
                raise Mistake("code pulse needs four numbers, mark and space of a 0, then of a 1")
        elif self.code != "plain":
            raise Mistake(f"code {self.code} is unknown")

    def check_lead(self):
        if self.code == "pulse":
            if len(self.lead) not in (0, 2):
                raise Mistake("a lead of code pulse is a mark and a space")
        elif self.code in ("uart", "clock"):
            if self.lead:
                raise Mistake(f"code {self.code} takes no lead, use a constant field")
        elif not self.lead:
            raise Mistake(f"code {self.code} needs a lead, so a receiver finds a first bit")
        elif self.code == "plain" and self.lead[0] == self.rest:
            raise Mistake("a lead has to leave level rest with its first bit")
        elif self.code == "flip" and self.lead[0] != int(self.kind):
            raise Mistake("a lead has to flip its line with its first bit")

    def fields(self, items, sent):
        """fields of one frame, `sent` holds those of a request if this is its reply"""
        out = []
        for item in items:
            if item == "check":
                if not self.check:
                    raise Mistake("a frame has a check, so a line check must describe one")
                out.append(Field("", self.check.bits))
                continue
            m = re.fullmatch(r"([a-z]\w*):(\d+)(?:\*(\w+)([+-]\d+)?)?(?:=(\S+))?", item)
            if not m:
                raise Mistake(f"cannot read {item}, write name:bits, name:bits=5 or name:bits*count")
            f = Field(m[1], int(m[2]))
            if not 1 <= f.bits <= 32:
                raise Mistake(f"{f.name} has {f.bits} bits, use 1 to 32")
            if self.char and f.bits % self.char:
                raise Mistake(f"{f.name} has {f.bits} bits, which is no whole number of characters")
            names = sent if sent is not None else {g.name: g for g in out if g.name}
            if m[3]:
                if m[3].isdigit():
                    f.times = (None, int(m[3]))
                elif m[3] in names:
                    f.times = (m[3], int(m[4] or 0))
                else:
                    raise Mistake(f"{m[3]} has to come before {f.name}")
            if sent is not None:
                if not m[5]:
                    raise Mistake(f"{f.name} of a reply needs = and what a device answers")
                f.expr = terms(m[5], sent)
                f.value = constant(f, sent)
            elif m[5] and ".." in m[5]:
                a, b = m[5].split("..")
                f.low, f.high = number(a), number(b)
            elif m[5]:
                f.value = number(m[5]) & f.mask
            out.append(f)
        if sum(f.times is not None for f in out) > 1:
            raise Mistake("a frame can repeat one field only")
        if self.char and any(f.bits % self.char for f in out):
            raise Mistake(f"check has {self.check.bits} bits, which is no whole number of characters")
        return out

    def words(self, f, count=None):
        """how often a field comes, for one count or as fewest and most"""
        name, add = f.times
        if name is None:
            return (add, add) if count is None else add
        c = next(g for g in self.send if g.name == name)
        if count is not None:
            return count + add
        return (c.value + add,) * 2 if c.value is not None else (c.low + add, c.high + add)

    def counts(self):
        """every value a count field can have, or one None if there is no such field"""
        for f in self.send + self.reply:
            if f.times and f.times[0]:
                c = next(g for g in self.send if g.name == f.times[0])
                return [c.value] if c.value is not None else list(range(c.low, c.high + 1))
        return [0]


def constant(f, sent):
    """value of a reply field which is one for every request"""
    v = 0
    for op, term in f.expr:
        if isinstance(term, tuple):
            if term[0] != "field" or sent[term[1]].value is None:
                return None
            term = sent[term[1]].value
        v = v + term if op == "+" else v - term if op == "-" else v ^ term
    return v & f.mask
