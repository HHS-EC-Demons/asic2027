"""tries own styles beside digits of others, tune.py digits.npz part"""

import sys
import time

import net
from chip import picked, words
from draw import TIMES, Digits, drawn, sets
from fit import count


def main(path, part):
    d, t = Digits(path), time.time()
    fit, choose, test = sets(d)
    for seed in (1, 2, 3):
        for each in ((None, 1.5), (4.0, 10.0))[part]:
            if each:
                TIMES["own"] = 40, each
            rows, y, weight = drawn(d, {k: v for k, v in fit.items() if each or k != "own"})
            m = net.fit(picked(rows), y, weight, seed=seed)
            print(f"own {each} seed {seed}")
            print(f"mean miss {count(m, d, choose):.2f}")
            count(m, d, {"own": test["own"]})
            print("\n".join(words(m)))
            print(f"{time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
