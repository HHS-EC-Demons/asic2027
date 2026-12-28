"""fits weights of programs/number.s, prints its data words and counts digits named right, fit.py digits.npz"""

import sys

import numpy as np

import net
from chip import KINDS, picked, words, zones
from choose import Least
from draw import NAMES, Digits, drawn, sets


def count(m, d, picks):
    """right names for each set and way to draw, as written and bent"""
    out = []

    def one(name, pick, turn):
        line, wrong = [], np.zeros((10, 10), int)
        for strength, times in ((0, 1), (1, 5000 // len(pick) + 1)):
            got = np.concatenate([net.named(m, picked(zones(d.rows(pick, 99 + k, strength, turn)), m["units"])) for k in range(times)])
            digit = np.tile(d.digit[pick], times)
            right = got == digit
            np.add.at(wrong, (digit[~right], got[~right]), 1)
            line.append(f"{right.sum()} of {len(right)} right, {100 * right.mean():.2f} percent")
            out.append((name, turn, strength, 100 - 100 * right.mean()))
        top = sorted(((wrong[a, b], a, b) for a in range(10) for b in range(10) if wrong[a, b]), reverse=True)[:6]
        print(f"{name} {NAMES[turn]}, {line[0]}, bent {line[1]}, most wrong {', '.join(f'{a} as {b} {n}' for n, a, b in top)}", flush=True)

    for turn in (0, 1, 2):
        for name, pick in picks.items():
            one(name, pick, turn)
    # 1, 4 and 7 may turn into each other when a hand leans
    for turn in (3, 4):
        for name, pick in picks.items():
            if name not in ("own", "leaning"):
                one(name + " 1 4 7", pick[np.isin(d.digit[pick], (1, 4, 7))], turn)
    return out


def main(path):
    d = Digits(path)
    fit, choose, test = sets(d)
    everyone = {name: np.concatenate([p[name] for p in (fit, choose) if name in p]) for name in fit | choose}
    rows, y, weight = drawn(d, everyone)
    x = zones(rows)
    units = Least(x, y, weight).pick()
    print("rows", " ".join(f"{KINDS[u // 4]}:{u % 4}" for u in units), flush=True)
    x = picked(x, units)
    best = None
    for seed in range(1, 7):
        m = net.fit(x, y, weight, seed=seed)
        miss = 100 * np.average(net.named(m, x) != y, weights=weight)
        print(f"seed {seed} misses {miss:.3f} percent of digits in its fit", flush=True)
        if best is None or miss < best[0]:
            best = miss, m | {"units": units}
    print("\n".join(words(best[1])))
    count(best[1], d, test)


if __name__ == "__main__":
    main(sys.argv[1])
