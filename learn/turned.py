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


class Flat:
    """frames of one length as columns, so many crcs are quick to try"""

    def __init__(self, side, step):
        self.side, self.step, self.cols = side, step, columns(side.rows, side.base)
        self.every = (1 << len(side.rows)) - 1
        self.basis = [(-1, 1, self.every, 0)]           # place of a column, its lowest bit, a sum and which columns this is
        self.clear = 0                                  # up to this place all columns differ enough to tell what each does
        for i, c in enumerate(self.cols):
            by = 1 << i
            if self.clear == i and len(self.basis) < len(side.rows) - 3:
                self.clear += 1
            if c not in (0, self.every):
                for _, low, v, made in self.basis:
                    if c & low:
                        c, by = c ^ v, by ^ made
                if c:
                    self.basis.append((i, c & -c, c, by))
                elif self.clear > i:
                    self.clear = i

    def made(self, t, start):
        """columns in front of a place which add up to t, or None"""
        by = 0
        for i, low, v, made in self.basis:
            if i >= start:
                break
            if t & low:
                t, by = t ^ v, by ^ made
        return None if t else by

    def cuts(self, crc):
        """ends of fields in front of repeated words, and bits of such a word, or None"""
        k, cols, base = crc.bits, self.cols, self.side.base
        long = base - k
        heard = [cols[base - k + b] if crc.turned else cols[base - 1 - b] for b in range(k)]
        ups = powers(crc.g, long)

        def target(b, start, word, t):
            for a in range(start, long, word or long + 1) if word else ():
                for i in range(a, a + word):
                    if ups[long - 1 - (2 * a + word - 1 - i)] >> b & 1:
                        t ^= cols[i]
            return t

        ways = [(long, 0)] * (long <= self.clear)
        for w in range(self.step, WIDE + 1, self.step):
            t = target(0, long - w, w, heard[0]) if w <= long else 0
            for start in range(long - 2 * w, -1, -w):
                for i in range(start, start + w):
                    if ups[long - 1 - (2 * start + w - 1 - i)] & 1:
                        t ^= cols[i]
                if start % self.step == 0 and start <= self.clear and self.made(t, start) is not None:
                    ways.append((start, w))
        for start, word in ways:
            got = []
            for b in range(k):
                got.append(self.made(target(b, start, word, heard[b]), start))
                if got[-1] is None:
                    break
            else:
                moved = {i: sum((by >> i & 1) << b for b, by in enumerate(got)) for i in range(start) if cols[i] not in (0, self.every)}
                cuts = cut_by(ups, moved, 0, start, long, self.step)
                if cuts is not None:
                    return cuts, word
        return None
