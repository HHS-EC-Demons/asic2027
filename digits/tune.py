"""tries longer fits and digits of website visitors, tune.py digits.npz seed"""

import sys
import time

import numpy as np

import net
from chip import picked, words
from draw import Digits, drawn, sets
from fit import count


def main(path, seed):
    d, t = Digits(path), time.time()
    fit, choose, _ = sets(d)
    web = choose["web"]
    half = d.writer[web] % 4 == 0
    for what, more, tests in [("web 0", web[half], web[~half]), ("web 1", web[~half], web[half]), ("plain", None, None)]:
        rows, y, weight = drawn(d, fit if more is None else fit | {"web": more})
        x = picked(rows)
        for epochs in (30, 100) if more is None else (30,):
            m = net.fit(x, y, weight, epochs, seed=seed)
            print(f"{what} epochs {epochs} seed {seed}")
            if more is None:
                print(f"mean miss {count(m, d, choose):.2f}")
                for k, part in enumerate((web[~half], web[half])):
                    count(m, d, {f"web {k}": part})
                print("\n".join(words(m)))
            else:
                count(m, d, {what: tests})
            print(f"{time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
