"""same whole numbers as programs/number.s works with, a word of four counts for each kind of dot and row of zones"""

import re

import numpy as np

try:
    from numba import njit, prange
except ImportError:
    prange = range

    def njit(*args, **_):
        return args[0] if args else lambda f: f

ALL = 0xffff
SOME = 0xeeee  # three dots of four, since a count of 16 would not fit

# kinds of dots, 14 of them are in programs/number.s
KINDS = ["ink", "H3", "across", "H5", "down", "V4", "V5", "falling", "D4", "D5", "rising", "E4", "E5"]
KINDS += ["top", "B", "side", "R", "corner", "TR", "BL", "BR"]
KINDS += ["right", "ledge", "rightd", "bay", "left", "leftu", "leftd", "leftud"]
KINDS += ["in", "inu", "cup", "hole", "empty", "emptyu", "sky", "emptyud", "nook", "iUR", "iDL", "iDR"]
USED = ["ink", "across", "down", "falling", "rising", "top", "side", "corner", "ledge", "bay", "cup", "hole", "sky", "nook"]
# rows of zones with weights, from choose.py
ROWS = [
    "falling:0 rising:0 top:0 side:0 corner:0 sky:0 nook:0",
    "ink:1 across:1 down:1 falling:1 top:1 side:1 corner:1 ledge:1 bay:1 cup:1 hole:1 nook:1",
    "ink:2 across:2 down:2 falling:2 rising:2 top:2 side:2 ledge:2 bay:2 cup:2 hole:2 nook:2",
    "down:3 rising:3 top:3 side:3 ledge:3",
]
ROWS = [KINDS.index(k) * 4 + int(r) for line in ROWS for k, r in (unit.split(":") for unit in line.split())]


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


def picked(rows):
    """counts which have weights, a line for each drawing"""
    x = zones(every(rows))
    return x.reshape(len(x), -1, 4)[:, ROWS].reshape(len(x), -1)


# words of our program with an extra for each digit, then with weights
EXTRA = [468 + d for d in range(10)]
PAGES = [[260 + 16 * d + i for i in range(12)] for d in range(10)]
OTHERS = [[48 + 24 * d + i for i in range(24)] for d in range(4)] + [[160 + 24 * d + i for i in range(24)] for d in range(4)]
OTHERS += [list(range(480, 504)), [*range(420, 432), *range(436, 448)]]


def words(m):
    """lines of data for programs/number.s, weights are 8 more there"""
    w = m["weights"].reshape(10, -1, 4) + 8
    w = w[..., 0] << 12 | w[..., 1] << 8 | w[..., 2] << 4 | w[..., 3]
    out = [f".word EXTRA {' '.join(str(v) for v in m['extra'] - m['extra'].min())}"]
    for d in range(10):
        at = PAGES[d] + OTHERS[d]
        out += [f".word {at[i]} " + " ".join(f"0x{v:04x}" for v in w[d, i:i + 12]) for i in (0, 12, 24)]
    return out


def read(path):
    """weights of programs/number.s"""
    held = {}
    for at, line in re.findall(r"^\.word (EXTRA|\d+) (.*)$", open(path).read(), re.M):
        for i, v in enumerate(line.split()):
            held[(EXTRA[0] if at == "EXTRA" else int(at)) + i] = int(v, 0)
    w = np.array([[held[at] for at in PAGES[d] + OTHERS[d]] for d in range(10)])
    return {"weights": (w[..., None] >> np.array([12, 8, 4, 0]) & 15).reshape(10, -1) - 8, "extra": np.array([held[at] for at in EXTRA])}
