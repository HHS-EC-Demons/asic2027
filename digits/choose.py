"""picks rows of zones for ROWS in chip.py, choose.py digits.npz"""

import sys

import numpy as np

from chip import KINDS, every, zones
from draw import Digits, drawn, sets

ROWS = 36  # four weights of 4 bits each, for every digit
MAPS = 14  # one for each slot


def flat(z):
    return np.concatenate([z.reshape(len(z), -1).astype(np.float32) / 4, np.ones((len(z), 1), np.float32)], 1)


class Least:
    """least squares over any part of all counts"""

    def __init__(self, x, y, w):
        self.kinds = x.shape[1]
        size = self.kinds * 16 + 1
        self.gram, self.right, self.last = np.zeros((size, size)), np.zeros((size, 10)), size - 1
        for at in range(0, len(x), 50000):
            f, g, v = flat(x[at:at + 50000]), np.eye(10, dtype=np.float32)[y[at:at + 50000]], w[at:at + 50000, None].astype(np.float32)
            self.gram += f.T @ (f * v)
            self.right += f.T @ (g * v)

    def solve(self, units):
        """units are numbers of zone rows, 4 times a map plus a row"""
        at = np.array([u * 4 + i for u in units for i in range(4)] + [self.last])
        c = np.linalg.solve(self.gram[np.ix_(at, at)] + np.eye(len(at)) * 20, self.right[at])
        return at, c, float((c * self.right[at]).sum())

    def pick(self, count, most):
        """adds best rows one by one, then swaps while that helps"""
        units = []

        def best(units):
            used = {u // 4 for u in units}
            free = [k * 4 + r for k in range(self.kinds) if len(used) < most or k in used for r in range(4) if k * 4 + r not in units]
            return max(free, key=lambda u: self.solve(units + [u])[2])

        while len(units) < count:
            units.append(best(units))
        now = self.solve(units)[2]
        for _ in range(25):
            out = max(units, key=lambda u: self.solve([v for v in units if v != u])[2])
            rest = [v for v in units if v != out]
            new = rest + [best(rest)]
            score = self.solve(new)[2]
            if score <= now * (1 + 1e-7):
                break
            units, now = new, score
        return units


def name(units):
    by = {}
    for u in sorted(units):
        by.setdefault(KINDS[u // 4], []).append(str(u % 4))
    return " ".join(f"{k}{'' if len(v) == 4 else ':' + ''.join(v)}" for k, v in by.items())


def main(path):
    d = Digits(path)
    rows, y, weight = drawn(d, sets(d)[0])
    units = Least(zones(every(rows)), y, weight).pick(ROWS, MAPS)
    print(name(units))


if __name__ == "__main__":
    main(sys.argv[1])
