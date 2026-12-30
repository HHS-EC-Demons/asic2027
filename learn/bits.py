#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""reads and writes frames of a description, as bits in order of time or as levels which last so many clocks"""

CLK = 60e6


class Wrong(Exception):
    """a frame does not suit a description"""


# ---- numbers ----
def times(f, v):
    """how often a field comes"""
    if not f.times:
        return 1
    name, add = f.times
    return add if name is None else v[name][0] + add


def pack(sheet, x, n):
    """n bits of a number as these go out, with parity where a description has some"""
    bits = f"{x:0{n}b}"
    if sheet.low_first:
        bits = bits[::-1]
    if sheet.parity is None:
        return bits
    step = sheet.char or n
    out = ""
    for at in range(0, n, step):
        part = bits[at:at + step]
        out += part + str(part.count("1") + sheet.parity & 1)
    return out


def total(check, words):
    state = check.start()
    for x, n in words:
        state = check.step(state, x, n)
    return check.end(state)


def encode(sheet, fields, v):
    """a frame without lead and stuffed bits, `v` holds a list of numbers for each field"""
    out, words = "", []
    for f in fields:
        for x in v[f.name] if f.name else [total(sheet.check, words)]:
            n = f.bits if f.name else sheet.check.bits
            words.append((x, n))
            out += pack(sheet, x, n)
    return out


class Row:
    """bits as `encode` writes these"""

    def __init__(self, row):
        self.row, self.at = row, 0

    def take(self):
        if self.at == len(self.row):
            raise Wrong("short")
        self.at += 1
        return self.row[self.at - 1]

    def over(self):
        if self.at < len(self.row):
            raise Wrong("long")


def decode(sheet, fields, row, asked=None):
    """numbers of a frame, `asked` are numbers of a request if this is its answer"""
    if isinstance(row, str):
        row = Row(row)
    v, words = {}, []
    for f in fields:
        n = f.bits if f.name else sheet.check.bits
        step = sheet.char or n
        got = []
        for _ in range(times(f, asked or v)):
            bits = ""
            for _ in range(0, n, step):
                part = "".join(row.take() for _ in range(step))
                if sheet.parity is not None and row.take() != str(part.count("1") + sheet.parity & 1):
                    raise Wrong("parity")
                bits += part
            x = int(bits[::-1] if sheet.low_first else bits, 2)
            if not f.name and x != total(sheet.check, words):
                raise Wrong("check")
            got.append(x)
            words.append((x, n))
        if f.name:
            v[f.name] = got
            if f.value is not None and any(x != f.value for x in got):
                raise Wrong("constant")
            if not f.times and not f.low <= got[0] <= f.high:
                raise Wrong("range")
    row.over()
    return v
