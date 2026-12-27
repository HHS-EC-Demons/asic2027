"""same whole numbers as programs/number.s works with, a word of four counts for each kind of stroke and row of zones"""

import numpy as np

try:
    from numba import njit, prange
except ImportError:
    prange = range

    def njit(*args, **_):
        return args[0] if args else lambda f: f

ALL = 0xffff
SOME = 0xeeee  # three dots of four, since a count of 16 would not fit

# what a dot of each kind is, r holds a row of ink, a and b rows above and below, up and down all ink there
KINDS = ["ink", "H3", "H4", "H5", "V3", "V4", "V5", "D3", "D4", "D5", "E3", "E4", "E5", "T", "B", "L", "R", "TL", "TR", "BL", "BR"]
KINDS += [side + way for side in ("right", "left", "in", "empty") for way in ("", "u", "d", "ud")] + ["iUL", "iUR", "iDL", "iDR"]


@njit(cache=True)
def back(x):
    """bits of a word from its other end"""
    out = 0
    for _ in range(16):
        out, x = out << 1 | x & 1, x >> 1
    return out


@njit(cache=True)
def tally(x):
    """dots in each half byte"""
    x -= x >> 1 & 0x5555
    return (x >> 2 & 0x3333) + (x & 0x3333)


@njit(cache=True)
def strokes(r, i, up, down):
    """dots of all kinds in row i, r has five empty rows below"""
    x, out, n = r[i], [0] * 41, 0
    a, b = r[i - 1] if i else 0, r[i + 1]
    out[0] = x & SOME
    h2 = x & x << 1
    h3 = h2 & x << 2
    out[1], out[2], out[3] = h3, h3 & x << 3, h3 & x << 3 & x << 4
    out[4] = x & b & r[i + 2]
    out[5] = out[4] & r[i + 3]
    out[6] = out[5] & r[i + 4]
    for k in range(3, 6):
        d = e = r[i + k - 1]
        for j in range(k - 2, -1, -1):
            d, e = d << 1 & r[i + j] & ALL, e >> 1 & r[i + j]
        out[4 + k], out[7 + k] = d, e
    T, B, L, R = x & ~a, x & ~b, x & ~(x >> 1), x & ~(x << 1)
    out[13], out[14], out[15], out[16], out[17], out[18], out[19], out[20] = T, B, L, R, T & L, T & R, B & L, B & R
    # ink only on the left, only on the right, on both sides, nowhere in this row
    y = back(x)
    right, left = (x - 1 | x) & ALL ^ x, back((y - 1 | y) & ALL ^ y)
    inside = back((y | -y) & ALL) & ~(x | x - 1) & ALL
    n = 21
    for side in (right, left, inside, 0 if x else ALL):
        for way in range(4):
            v = side & (up if way & 1 else ~up) & (down if way & 2 else ~down)
            out[n] = v & SOME
            n += 1
    out[37], out[38], out[39], out[40] = ~x & a & x >> 1, ~x & a & x << 1, ~x & b & x >> 1, ~x & b & x << 1
    return out


@njit(cache=True)
def counts(rows):
    """a word for each kind and row of zones, leftmost zone in its high half byte"""
    r = [int(v) for v in rows] + [0] * 5
    out = np.zeros((41, 4), np.uint16)
    up, down = 0, [0] * 16
    for i in range(14, -1, -1):
        down[i] = down[i + 1] | r[i + 1]
    for i in range(16):
        kinds = strokes(r, i, up, down[i])
        for k in range(41):
            out[k, i >> 2] = (int(out[k, i >> 2]) + tally(kinds[k] & ALL)) & ALL
        up |= r[i]
    return out


@njit(cache=True, parallel=True)
def every(rows):
    out = np.zeros((len(rows), 41, 4), np.uint16)
    for n in prange(len(rows)):
        out[n] = counts(rows[n])
    return out


def zones(words):
    """four counts of each word, from left to right"""
    return (words[..., None] >> np.array([12, 8, 4, 0], np.uint16) & 15).astype(np.uint8)
