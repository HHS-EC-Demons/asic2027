"""how many digits of each set programs/number.s names right, worked out as our chip does, measure.py digits.npz number.s"""

import re
import sys

import numpy as np

from draw import Digits, sets


def shapes(path):
    """ten drawings our program compares with"""
    text, out = open(path).read(), np.zeros(192, np.uint16)
    for at, line in re.findall(r"^\.word SHAPES\+(\d+)((?: 0x[0-9a-f]+)+)", text, re.M):
        for i, word in enumerate(line.split()):
            out[int(at) + i] = int(word, 16)
    # queue 1 lies in between
    return np.stack([out[d * 16 + (0 if d < 5 else 32):][:16] for d in range(10)])


def named(rows, ten):
    """digit whose copy fails last"""
    differ = np.unpackbits((rows[:, None] ^ ten[None]).view(np.uint8), axis=2).sum(2).astype(np.int64)
    return (8192 - 16 * differ + np.arange(10)).argmax(1)


def main(path, program):
    d, ten = Digits(path), shapes(program)
    _, val = sets(d)
    for name, pick in val.items():
        for strength in (0, 1):
            got = named(d.rows(pick, 99, strength), ten)
            right = got == d.digit[pick]
            each = " ".join(f"{100 * right[d.digit[pick] == v].mean():.0f}" for v in range(10))
            print(f"{name}{' bent' if strength else ''}: {right.sum()} of {len(pick)} right, {100 * right.mean():.1f} percent, by digit {each}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
