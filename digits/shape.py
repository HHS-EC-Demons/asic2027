"""compares ways to make a picture from a path, shape.py digits.npz part parts"""

import sys
import time

import numpy as np

import net
from draw import Digits
from look import NAMES, zones
from sweep import ORDER, drawn


def main(path, part, parts):
    d = Digits(path)
    some = [NAMES.index(k) for k in ORDER]
    ways = [(13.0, 1.15, 0.0), (13.0, 1.15, 1.0), (13.0, 1.0, 0.0), (13.0, 1.3, 0.0), (12.0, 1.15, 0.0), (12.0, 1.15, 1.0), (12.0, 1.15, 0.5), (12.0, 1.3, 0.0),
            (13.6, 1.0, 0.0), (13.6, 1.15, 0.0), (13.0, 0.85, 0.0), (11.0, 1.15, 1.0), (13.0, 1.5, 0.0), (12.0, 1.0, 1.0), (13.0, 1.15, 0.5), (13.0, 1.0, 1.0)]
    for way in ways[part::parts]:
        t = time.time()
        d.long, d.pen, d.mid = way
        rows, y, w, tests = drawn(d)
        x = zones(rows)[:, some]
        seen = {n: (zones(r)[:, some], v) for n, (r, v) in tests.items()}
        for n, hidden in ((8, 10), (14, 14)):
            misses = []
            for seed in (1, 2, 3):
                f = net.SQUASH["4"]
                m = net.fit(f(x[:, :n]).reshape(len(x), -1), y, w, hidden, seed=seed)
                misses.append([100 * np.mean(net.scores(m, f(z[:, :n]).reshape(len(z), -1)).argmax(1) != v) for z, v in seen.values()])
            miss = np.mean(misses, 0)
            print(f"long {way[0]} pen {way[1]} mid {way[2]} maps {n:2} hidden {hidden} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}  {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
