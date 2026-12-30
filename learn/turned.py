#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds a crc which takes each field from its other end, so places where fields end are part of this puzzle

a bit in place i of a field from a to b counts like one in place a + b - 1 - i of a common crc
"""

from checks import Crc, crc_of, divisor, lefts, power, rest, starts, times, turn
from rule import WIDE, columns

PROOF = 14              # so many bits have to fit beyond what cuts leave open, or all may do so by chance
CUT = 5                 # bits which one more cut leaves open
KNOWN = {3: (0x3,), 4: (0x3, 0xF), 5: (0x05, 0x09, 0x15), 6: (0x03, 0x07, 0x19, 0x27, 0x2F), 7: (0x09, 0x45, 0x4F, 0x65),
         8: (0x07, 0x1D, 0x2F, 0x31, 0x39, 0x49, 0x9B, 0xA7, 0xCF, 0xD5), 10: (0x175, 0x233, 0x3D9), 11: (0x307, 0x385),
         12: (0x80F, 0xD31, 0xF13), 13: (0x1CF5,), 14: (0x805, 0x202D, 0x372B), 15: (0x4599, 0x6815),
         16: (0x0589, 0x080B, 0x1021, 0x1DCF, 0x3D65, 0x5935, 0x6F63, 0x755B, 0x8005, 0x8BB7, 0xA097, 0xC867)}


def swap(row, cuts, word, k):
    """a frame with each field turned around, so a common crc fits"""
    out, a = "", 0
    for b in cuts:
        out += turn(row[a:b])
        a = b
    end = len(row) - k
    while word and a < end:
        out += turn(row[a:a + word])
        a += word
    return out + row[end:]


def solve(cols, targets):
    """each target as an xor of columns, returns a mask of these for each, or None"""
    basis = []
    for i, c in enumerate(cols):
        by = 1 << i
        for low, v, made in basis:
            if c & low:
                c, by = c ^ v, by ^ made
        if c:
            basis.append((c & -c, c, by))
    out = []
    for t in targets:
        by = 0
        for low, v, made in basis:
            if t & low:
                t, by = t ^ v, by ^ made
        if t:
            return None
        out.append(by)
    return out


def shapes(side, k, step):
    """where repeated words start and how long one is, none first"""
    long = side.base - k
    if side.each:
        return [(long, side.each)] + [(long - side.each, side.each)] * (long >= side.each)
    return [(long, 0)] + [(long - n * w, w) for w in range(step, WIDE + 1, step) for n in range(2, long // w + 1)]
