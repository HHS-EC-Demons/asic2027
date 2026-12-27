"""tries limits of straightening, tune.py digits.npz part"""

import sys
import time

import numpy as np

import net
from chip import KINDS, picked, zones
from choose import Least
from draw import Digits, drawn, sets
from fit import count


def main(path, part):
    d, t = Digits(path), time.time()
    d.lean, d.most = [(0.0, 1.0), (0.2, 1.5), (0.3, 1.5), (0.4, 1.5), (0.7, 1.5), (0.4, 1.3)][part]
    fit, choose, test = sets(d)
    choose |= {name: test[name] for name in ("own", "leaning")}
    rows, y, weight = drawn(d, fit)
    x = zones(rows)
    units = Least(x, y, weight).pick()
    print("rows", " ".join(f"{KINDS[u // 4]}:{u % 4}" for u in units), f"{time.time() - t:.0f} s", flush=True)
    x = picked(x, units)
    for seed in (1, 2):
        out = count(net.fit(x, y, weight, seed=seed) | {"units": units}, d, choose)
        others = [r for r in out if r[0] not in ("own", "leaning")]
        for turn in range(5):
            print(f"lean {d.lean} most {d.most} seed {seed} turn {turn}", " ".join(f"{name} {miss:.2f}" if s == 0 else f"{miss:.2f}" for name, k, s, miss in out if k == turn),
                  f"mean {np.mean([r[3] for r in others if r[1] == turn]):.2f}")
        print(f"lean {d.lean} most {d.most} seed {seed} all mean {np.mean([r[3] for r in others if r[1] < 3]):.2f}  {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
