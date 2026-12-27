"""fits weights of programs/number.s, prints them and counts digits named right, fit.py digits.npz"""

import sys

import numpy as np

import net
from chip import picked, words
from draw import Digits, drawn, sets


def count(m, d, picks):
    """right names in each set, as written and bent"""
    miss = []
    for name, pick in picks.items():
        for strength, times in ((0, 1), (1, 5000 // len(pick) + 1)):
            right = np.concatenate([net.named(m, picked(d.rows(pick, 99 + k, strength))) == d.digit[pick] for k in range(times)])
            each = " ".join(f"{100 * right[np.tile(d.digit[pick], times) == v].mean():.1f}" for v in range(10))
            print(f"{name}{' bent' if strength else ''}, {right.sum()} of {len(right)} right, {100 * right.mean():.2f} percent, by digit {each}", flush=True)
            miss.append(100 - 100 * right.mean())
    return np.mean(miss)


def main(path):
    d = Digits(path)
    fit, choose, test = sets(d)
    everyone = {name: np.concatenate([p[name] for p in (fit, choose) if name in p]) for name in fit | choose}
    rows, y, weight = drawn(d, everyone)
    x = picked(rows)
    best = None
    for seed in range(1, 7):
        m = net.fit(x, y, weight, seed=seed)
        miss = 100 * np.average(net.named(m, x) != y, weights=weight)
        print(f"seed {seed} misses {miss:.3f} percent of digits in its fit", flush=True)
        if best is None or miss < best[0]:
            best = miss, m
    print("\n".join(words(best[1])))
    count(best[1], d, test)


if __name__ == "__main__":
    main(sys.argv[1])
