#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds a crc, a sum or an xor at the end of frames without knowing any of its numbers

a row is a frame as a text of 0 and 1 in order of time, its last bits are its check
"""


def turn(bits):
    return bits[::-1]


# ---- crc ----
def rest(a, g):
    """what is left of a polynomial"""
    n = g.bit_length()
    while a.bit_length() >= n:
        a ^= g << a.bit_length() - n
    return a


def divisor(a, b):
    while b:
        a, b = b, rest(a, b)
    return a


def generator(rows):
    """two frames of one length differ by a multiple of a crc polynomial, whatever its first value is"""
    first, g = {}, 0
    for r in rows:
        v = int(r, 2)
        d = v ^ first.setdefault(len(r), v)
        if d:
            g = divisor(g, d // (d & -d))       # a crc polynomial has a 1 at its low end, so zeros there tell nothing
            if g < 8:
                return 0
    return g


def times(a, b, g):
    out = 0
    while b:
        if b & 1:
            out ^= a
        a, b = rest(a << 1, g), b >> 1
    return out


def power(n, g):
    """x to n, also for n below 0"""
    k = g.bit_length() - 1
    step = 2 if n >= 0 else (g ^ 1 | 1 << k) >> 1 if g & 1 else 0
    if n < 0:
        step = (g >> 1) if g & 1 else 0         # x times this is g + 1, so 1
    out, n = rest(1, g), abs(n)
    step = rest(step, g)
    while n:
        if n & 1:
            out = times(out, step, g)
        step, n = times(step, step, g), n >> 1
    return out
