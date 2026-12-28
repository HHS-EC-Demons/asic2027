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
MOST = 0xeeee  # three dots of four, since a count of 16 would not fit
KINDS = ["ink", "across", "down", "falling", "rising", "top", "side", "corner", "ledge", "bay", "cup", "hole", "sky", "nook"]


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
def kinds(r, i, up, down):
    """dots of each kind in row i, r has two empty rows below, up and down hold all ink of rows above and below"""
    x, above, b, c, y = r[i], r[i - 1] if i else 0, r[i + 1], r[i + 2], back(r[i])
    left, two = x & ~(x >> 1), x & x << 1
    after = (x - 1 | x) & ALL ^ x
    amid = back((y | -y) & ALL) & ~(x | x - 1)
    bare = 0 if x else ALL
    return [x & MOST, two & two << 2, x & b & c, x & b << 1 & c << 2, x & b >> 1 & c >> 2, x & ~above, left, left & ~above,
            after & up & ~down & MOST, after & up & down & MOST, amid & ~up & down & MOST, amid & up & down & MOST,
            bare & ~up & down & MOST, ~x & above & x >> 1]


@njit(cache=True)
def counts(rows):
    """a word for each kind and row of zones, leftmost zone in its high half byte"""
    r = [int(v) for v in rows] + [0, 0]
    out = np.zeros((14, 4), np.uint16)
    up, down = 0, [0] * 16
    for i in range(14, -1, -1):
        down[i] = down[i + 1] | r[i + 1]
    for i in range(16):
        dots = kinds(r, i, up, down[i])
        for k in range(14):
            out[k, i >> 2] = (int(out[k, i >> 2]) + tally(dots[k] & ALL)) & ALL
        up |= r[i]
    return out


@njit(cache=True, parallel=True)
def every(rows):
    out = np.zeros((len(rows), 14, 4), np.uint16)
    for n in prange(len(rows)):
        out[n] = counts(rows[n])
    return out


def zones(rows):
    """counts of each drawing, by kind, then row and column of zones"""
    return (every(rows)[..., None] >> np.array([12, 8, 4, 0], np.uint16) & 15).astype(np.uint8)


def picked(x, units):
    """counts of some rows of zones, a unit is 4 times its kind plus its row"""
    return x.reshape(len(x), -1, 4)[:, units].reshape(len(x), -1)


# where programs/number.s holds 36 words for each digit
PLACES = [[260 + 16 * d + i for i in range(12)] + [at + i for i in range(24)] for d, at in enumerate([48, 72, 96, 120, 160, 184, 208, 232, 480])]
PLACES += [[*range(404, 416), *range(420, 432), *range(436, 448)]]


def words(m):
    """lines of data for programs/number.s, weights are 8 more there"""
    masks = [sum(1 << u // 4 for u in m["units"] if u % 4 == row) for row in range(4)]
    w = m["weights"][:10].reshape(10, -1, 4) + 8
    w = w[..., 0] << 12 | w[..., 1] << 8 | w[..., 2] << 4 | w[..., 3]
    out = [f".word CHOSEN {' '.join(f'0x{v:04x}' for v in masks)}", f".word EXTRA {' '.join(str(v) for v in m['extra'] - m['extra'].min())}"]
    for d in range(10):
        out += [f".word {PLACES[d][i]} " + " ".join(f"0x{v:04x}" for v in w[d, i:i + 12]) for i in (0, 12, 24)]
    return out


def read(path):
    """rows of zones and weights of programs/number.s, a last sum without weights is for no digit"""
    lines = dict(re.findall(r"^\.word (CHOSEN|EXTRA|\d+) (.*)$", open(path).read(), re.M))
    held = {int(at) + i: int(v, 16) for at, line in lines.items() if at.isdecimal() for i, v in enumerate(line.split())}
    w = np.array([[held[at] for at in place] for place in PLACES])
    return {
        "units": [k * 4 + row for row, mask in enumerate(lines["CHOSEN"].split()) for k in range(14) if int(mask, 16) >> k & 1],
        "weights": np.concatenate([(w[..., None] >> np.array([12, 8, 4, 0]) & 15).reshape(10, -1) - 8, np.zeros((1, w.shape[1] * 4), int)]),
        "extra": np.array([int(v) for v in lines["EXTRA"].split()]),
    }
