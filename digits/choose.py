"""picks maps, or single rows of zones, for one straight sum per digit, choose.py digits.npz part parts"""

import sys
import time

import numpy as np

import net
from chip import KINDS, every, zones
from draw import Digits, drawn, sets

ROWS = 36  # four weights of 4 bits each, for every digit
MAPS = 14  # one for each slot


def tests(d):
    """bent ones many times, so few writers still give a steady number"""
    _, val = sets(d)
    out = {}
    for n, p in val.items():
        times = {"mnist": 1, "pen": 4}.get(n, 12)
        out[n] = zones(every(d.rows(p))), d.digit[p]
        out[n + " bent"] = np.concatenate([zones(every(d.rows(p, 99 + k, 1.0))) for k in range(times)]), np.tile(d.digit[p], times)
    return out


def flat(z):
    return np.concatenate([z.reshape(len(z), -1).astype(np.float32) / 4, np.ones((len(z), 1), np.float32)], 1)


class Least:
    """least squares over any part of all counts"""

    def __init__(self, x, y, w):
        size = x.shape[1] * 16 + 1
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
            free = [k * 4 + r for k in range(len(KINDS)) if len(used) < most or k in used for r in range(4) if k * 4 + r not in units]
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


def packed(units, m):
    """weights as our program holds them, four in a word and 8 more than they are, a line for each digit"""
    w = m["v"].reshape(10, len(units), 4) + 8
    return [" ".join(f"{a << 12 | b << 8 | c << 4 | d:04x}" for a, b, c, d in digit) + f" {b}" for digit, b in zip(w, m["b"])]


def main(path, part, parts):
    d = Digits(path)
    for way in [(13.4, 1.0, 1.0), (13.4, 0.9, 1.0), (13.0, 1.0, 1.0), (13.6, 1.0, 1.0)][part::parts]:
        t = time.time()
        d.long, d.pen, d.mid = way
        rows, y, w, _ = drawn(d)
        x = zones(every(rows))
        seen = tests(d)
        least = Least(x, y, w)
        for most in (MAPS, 12):
            units = sorted(least.pick(ROWS, most), key=lambda u: (u % 4, u // 4))
            at = np.array([u * 4 + i for u in units for i in range(4)])
            best = None
            for seed in (1, 2, 3):
                m = net.fit(x.reshape(len(x), -1)[:, at], y, w, 0, (7, False), seed=seed)
                miss = [100 * np.mean(net.scores(m, z.reshape(len(z), -1)[:, at]).argmax(1) != v) for z, v in seen.values()]
                print(f"long {way[0]} pen {way[1]} mid {way[2]} kinds {most} seed {seed} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s  {name(units)}", flush=True)
                if best is None or np.mean(miss) < best[0]:
                    best = np.mean(miss), m
            print("units", " ".join(f"{KINDS[u // 4]}:{u % 4}" for u in units))
            print("\n".join(f"digit {k} {line}" for k, line in enumerate(packed(units, best[1]))), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
