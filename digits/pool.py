"""looks for maps made of a few taps that tell digits apart best, pool.py digits.npz seed minutes"""

import sys
import time

import numpy as np
from numba import njit, prange

import net
from draw import Digits
from look import M, NAMES, zones
from sweep import ORDER, sets


@njit(cache=True, parallel=True)
def tap(rows, taps):
    """dots per zone where every tap meets its level, a tap is dy, dx, level"""
    out = np.zeros((len(rows), 16), np.uint8)
    for n in prange(len(rows)):
        for i in range(16):
            m = 0xffff
            for k in range(len(taps)):
                j = i + taps[k, 0]
                r = int(rows[n, j]) if 0 <= j < 16 else 0
                r = (r << taps[k, 1] if taps[k, 1] >= 0 else r >> -taps[k, 1]) & 0xffff
                m &= r if taps[k, 2] else r ^ 0xffff
            for c in range(4):
                v = m >> (12 - 4 * c) & 15
                out[n, (i >> 2) * 4 + c] += (v & 1) + (v >> 1 & 1) + (v >> 2 & 1) + (v >> 3)
    return out


def some_taps(rng):
    n = rng.integers(2, 5)
    high, wide = rng.integers(1, 6), rng.integers(1, 5)
    while True:
        taps = {(int(rng.integers(0, high)), int(rng.integers(-wide, wide + 1))) for _ in range(n)}
        if len(taps) == n or high * (2 * wide + 1) < n:
            break
    least = min(a for a, _ in taps)
    levels = [int(rng.random() < 0.65) for _ in taps]
    return np.array([(a - least, b, v) for (a, b), v in zip(sorted(taps), levels)], np.int64)


def near(taps, rng):
    """one small change"""
    t = taps.copy()
    k = rng.integers(len(t))
    kind = rng.integers(4)
    if kind == 0 and len(t) > 2:
        t = np.delete(t, k, 0)
    elif kind == 1 and len(t) < 5:
        t = np.concatenate([t, [[rng.integers(0, 5), rng.integers(-4, 5), rng.random() < 0.65]]])
    elif kind == 2:
        t[k, 2] ^= 1
    else:
        t[k, 0] += rng.integers(-1, 2)
        t[k, 1] += rng.integers(-1, 2)
    t[:, 0] -= t[:, 0].min()
    return t if len({(a, b) for a, b, _ in t}) == len(t) and t[:, 0].max() < 7 else taps


class Pick:
    def __init__(self, y, w):
        self.w = np.sqrt(w / w.mean()).astype(np.float32)[:, None]
        self.y = (np.eye(10, dtype=np.float32)[y] - 0.1) * self.w
        self.maps = []

    def ready(self, maps):
        """solves for maps already taken"""
        self.maps = maps
        self.s = np.concatenate([np.ones((len(self.y), 1), np.float32)] + [m.astype(np.float32) / 4 for m in maps], 1) * self.w
        a = (self.s.T @ self.s).astype(np.float64)
        self.inv = np.linalg.inv(a + np.eye(len(a)) * 5)
        self.right = (self.s.T @ self.y).astype(np.float64)
        self.c = self.inv @ self.right
        self.left = float((self.y ** 2).sum()) - float((self.right * self.c).sum())

    def gain(self, m):
        """how much of what is left one more map explains"""
        f = m.astype(np.float32) / 4 * self.w
        cross = (self.s.T @ f).astype(np.float64)
        g = (f.T @ f).astype(np.float64) - cross.T @ self.inv @ cross + np.eye(16) * 5
        r = (f.T @ self.y).astype(np.float64) - cross.T @ self.c
        return float((r * np.linalg.solve(g, r)).sum()) / self.left


def main(path, seed, minutes):
    rng = np.random.default_rng(seed)
    d = Digits(path)
    fit, val = sets(d)
    rows, y, w = [], [], []
    for name, n, weight in (("mnist", 2, 1.0), ("pen", 12, 1.5), ("uji", 40, 1.5)):
        for k in range(n):
            rows.append(d.rows(fit[name], k + 1, 1.0))
            y.append(d.digit[fit[name]])
            w.append(np.full(len(fit[name]), weight))
    rows, y, w = np.concatenate(rows), np.concatenate(y), np.concatenate(w)
    fixed = zones(rows)
    p = Pick(y, w)
    began = time.time()
    count = 10
    names, maps = [], []

    def hunt(others, seconds):
        p.ready(others)
        pool = [(p.gain(fixed[:, k]), NAMES[k]) for k in range(M)]
        until = time.time() + seconds
        while time.time() < until:
            if rng.random() < 0.5 or len(pool) < 60:
                t = some_taps(rng)
            else:
                pool.sort(key=lambda a: -a[0])
                old = [t for _, t in pool[:12] if not isinstance(t, str)]
                if not old:
                    continue
                t = near(old[rng.integers(len(old))], rng)
            pool.append((p.gain(tap(rows, t)), t))
        pool.sort(key=lambda a: -a[0])
        gain, best = pool[0]
        m = fixed[:, NAMES.index(best)] if isinstance(best, str) else tap(rows, best)
        print(f"{time.time() - began:.0f} s, {len(pool)} tried, gain {gain:.4f}, left {p.left:.0f},", best if isinstance(best, str) else best.tolist(), flush=True)
        return best, m

    for _ in range(count):
        best, m = hunt(maps, minutes * 60 / count / 2.5)
        names.append(best)
        maps.append(m)
    # each once more, now that others are known
    for k in range(count):
        best, m = hunt(maps[:k] + maps[k + 1:], minutes * 60 / count / 1.7)
        names[k], maps[k] = best, m
    p.ready(maps)
    print("left", p.left)
    print("TAPS =", [n if isinstance(n, str) else n.tolist() for n in names])

    def features(r):
        z = zones(r)
        return np.stack([z[:, NAMES.index(n)] if isinstance(n, str) else tap(r, n) for n in names], 1)

    tests = [(features(d.rows(q, 99, s)), d.digit[q]) for q in val.values() for s in (0, 1)]
    x = np.stack(maps, 1)
    order = [NAMES.index(n) for n in ORDER[:count]]
    old = [(zones(d.rows(q, 99, s))[:, order], d.digit[q]) for q in val.values() for s in (0, 1)]
    for label, a, t in (("found", x, tests), ("fixed", fixed[:, order], old)):
        for n in (6, 8, 10):
            for hidden, top in ((0, 7), (14, 1), (14, 7)):
                f = net.SQUASH["4"]
                m = net.fit(f(a[:, :n]).reshape(len(a), -1), y, w, hidden, top)
                miss = [100 * np.mean(net.scores(m, f(z[:, :n]).reshape(len(z), -1)).argmax(1) != v) for z, v in t]
                print(f"{label} maps {n:2} hidden {hidden:2} top {top} miss", " ".join(f"{v:5.2f}" for v in miss), f"mean {np.mean(miss):.2f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), float(sys.argv[3]))
