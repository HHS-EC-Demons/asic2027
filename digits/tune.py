"""tries to straighten drawings before dots are made, tune.py digits.npz part"""

import sys
import time

import numpy as np

import net
from chip import KINDS, USED, every, zones
from choose import Least
from draw import Digits, drawn, sets

PLACES = [KINDS.index(k) for k in USED]


def main(path, part):
    d, t = Digits(path), time.time()
    d.lean, d.even = [(0, 1), (1, 1), (0, 0.6), (1, 0.6), (1, 0.4), (0.7, 0.8), (0.6, 0.6), (1, 0.8)][part]
    fit, choose, test = sets(d)
    choose["own"] = test["own"]
    rows, y, weight = drawn(d, fit)
    x = zones(every(rows)[:, PLACES])
    units = sorted(Least(x, y, weight).pick(36, 14), key=lambda u: (u % 4, u // 4))
    at = np.array([u * 4 + i for u in units for i in range(4)])
    x = x.reshape(len(x), -1)[:, at]
    print("rows", " ".join(f"{USED[u // 4]}:{u % 4}" for u in units), f"{time.time() - t:.0f} s", flush=True)
    seen = {}
    for name, pick in choose.items():
        for way in range(3):
            for strength, times in ((0, 1), (1, 5000 // len(pick) + 1)):
                z = np.concatenate([zones(every(d.rows(pick, 99 + k, strength, way))[:, PLACES]) for k in range(times)])
                seen[name, way, strength] = z.reshape(len(z), -1)[:, at], np.tile(d.digit[pick], times)
    for seed in (1, 2):
        m = net.fit(x, y, weight, seed=seed)
        miss = {k: 100 * np.mean(net.named(m, z) != v) for k, (z, v) in seen.items()}
        for way in range(3):
            print(f"lean {d.lean} even {d.even} seed {seed} way {way}", " ".join(f"{name} {miss[name, way, 0]:.2f} {miss[name, way, 1]:.2f}" for name in choose),
                  f"mean {np.mean([v for k, v in miss.items() if k[1] == way and k[0] != 'own']):.2f}")
        print(f"lean {d.lean} even {d.even} seed {seed} all mean {np.mean([v for k, v in miss.items() if k[0] != 'own']):.2f}  {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
