"""draws digits of data.py as dots, as they are or bent like a hurried hand with a mouse would"""

import math

import numpy as np
from numba import njit, prange

from number import LEAN, WIDER, dots, flat
from styles import LEANING, WAYS, ways


@njit(cache=True)
def bend(p, lines, path, strength):
    """new points and lines, path tells whether points follow a pen"""
    n = len(p)
    q = p.astype(np.float64)
    for k in range(2):
        q[:, k] -= (q[:, k].min() + q[:, k].max()) / 2
    size = max(q[:, 0].max(), q[:, 1].max()) * 2
    q /= size if size > 0 else 1.0
    # slow waves
    for k in range(2):
        for _ in range(3):
            fx, fy = np.random.uniform(-1.6, 1.6), np.random.uniform(-1.6, 1.6)
            turn, high = np.random.uniform(0, 2 * math.pi), np.random.normal(0, 0.016 * strength)
            for i in range(n):
                q[i, k] += high * math.sin(2 * math.pi * (fx * p[i, 0] / (size + 1e-9) + fy * p[i, 1] / (size + 1e-9)) + turn)
    wide, slant, turn = math.exp(np.random.normal(0, 0.12 * strength)), np.random.normal(0, 0.14 * strength), np.random.normal(0, 0.09 * strength)
    c, s = math.cos(turn), math.sin(turn)
    shake = 0.007 * strength if path else 0.003 * strength
    ex = ey = 0.0
    for i in range(n):
        x, y = q[i, 0] * wide - q[i, 1] * slant, q[i, 1]
        ex, ey = 0.7 * ex + np.random.normal(0, shake), 0.7 * ey + np.random.normal(0, shake)
        q[i, 0], q[i, 1] = c * x - s * y + ex, s * x + c * y + ey
    # whole steps of a pad, small and large
    high = math.exp(np.random.uniform(math.log(16.0), math.log(110.0)))
    for k in range(2):
        q[:, k] = np.floor(q[:, k] * high + np.random.uniform(0, 1))
    if not path:
        return q, lines
    # a fast hand leaves few points
    step = 1 + int(np.random.uniform(0, 1) ** 2 * 5)
    new = np.empty_like(lines)
    m, last, since = 0, 0, 0
    for i in range(len(lines)):
        a, b = lines[i, 0], lines[i, 1]
        if a == b:
            last, since = b, 0
        else:
            since += 1
            end = i + 1 == len(lines) or lines[i + 1, 0] == lines[i + 1, 1]
            if since < step and not end:
                continue
            since = 0
        new[m, 0], new[m, 1] = last, b
        last = b
        m += 1
    return q, new[:m]


# new x and y as sums of old ones, first drawn along our pad, then upright on a screen while our pad lies tilted in a page
TURNS = np.array([[[1, 0], [0, 1]], [[0.669, -0.054], [0.155, 1]], [[0.922, -0.09], [0.068, 1]], [[1, -0.35], [0, 1]], [[1, 0.35], [0, 1]]])
NAMES = ["along", "wide screen", "phone", "leaning right", "leaning left"]
SHARE = [0.4, 0.4, 0.2]  # of first three in a mix


@njit(cache=True, parallel=True)
def draw(points, lines, point_at, line_at, paths, pick, turns, seed, strength, lean, most):
    """rows of dots for each picked digit"""
    out = np.zeros((len(pick), 16), np.uint16)
    for k in prange(len(pick)):
        i = pick[k]
        q, t, m = points[point_at[i]:point_at[i + 1]].astype(np.float64), lines[line_at[i]:line_at[i + 1]], TURNS[turns[k]]
        for n in range(len(q)):
            x, y = q[n, 0], q[n, 1]
            q[n, 0], q[n, 1] = m[0, 0] * x + m[0, 1] * y, m[1, 0] * x + m[1, 1] * y
        if strength > 0:
            np.random.seed(seed * 1000003 + k)
            q, t = bend(q, t, paths[i], strength)
        out[k] = dots(q, t, lean, most)
    return out


def joined(d, name, digits):
    """arrays of data.py with one more set, digits come with strokes"""
    more = {k: [] for k in d}
    for digit, strokes in digits:
        points, lines = flat(strokes)
        for k, v in {"set": len(d["names"]), "digit": digit, "writer": 0, "point_n": len(points), "line_n": len(lines)}.items():
            more[k].append([v])
        more["points"].append(points)
        more["lines"].append(lines)
    more["names"] = [[name]]
    return {k: np.concatenate([v, np.concatenate(more[k]).astype(v.dtype if k != "names" else str)]) for k, v in d.items()}


class Digits:
    lean, most = LEAN, WIDER

    def __init__(self, path):
        d = dict(np.load(path))
        for name, text, seed in (("own", WAYS + LEANING, 1), ("own test", WAYS, 2), ("leaning test", LEANING, 2)):
            d = joined(d, name, list(ways(text, 10, seed)))
        self.names = list(d["names"])
        self.set, self.digit, self.writer = d["set"], d["digit"].astype(np.int64), d["writer"]
        self.points, self.lines = d["points"], d["lines"]
        self.point_at = np.concatenate([[0], np.cumsum(d["point_n"])]).astype(np.int64)
        self.line_at = np.concatenate([[0], np.cumsum(d["line_n"])]).astype(np.int64)
        self.paths = np.array([not n.startswith("mnist") for n in self.names])[self.set]

    def of(self, name):
        return np.nonzero(self.set == self.names.index(name))[0]

    def rows(self, pick, seed=0, strength=0.0, turn=None):
        """turn is a place in TURNS, or none for a mix"""
        turns = np.random.default_rng(seed).choice(3, len(pick), p=SHARE) if turn is None else np.full(len(pick), turn)
        return draw(self.points, self.lines, self.point_at, self.line_at, self.paths, np.asarray(pick, np.int64), turns, seed, float(strength), self.lean, self.most)


# bent copies of each digit to fit with, and what each counts
TIMES = {"mnist": (5, 1.0), "pen": (30, 1.5), "uji": (100, 1.5), "web": (60, 1.5), "own": (40, 1.5)}


def sets(d):
    """places of digits to fit with, to choose with, and to test with, writers of test digits are in no other part"""
    mnist, pen, uji, web = (d.of(name) for name in ("mnist", "pen", "uji", "web"))
    by_uji, by_web = d.writer[uji], d.writer[web]
    return (
        {"mnist": mnist[:50000], "pen": pen[:6000], "uji": uji[by_uji < 30], "own": d.of("own")},
        {"mnist": mnist[50000:], "pen": pen[6000:], "uji": uji[(by_uji >= 30) & (by_uji < 40)], "web": web[by_web % 2 == 0]},
        {"mnist": d.of("mnist test"), "pen": d.of("pen test"), "uji": uji[by_uji >= 40], "web": web[by_web % 2 == 1], "own": d.of("own test"), "leaning": d.of("leaning test")},
    )


def drawn(d, picks):
    """rows of dots for bent copies, digits, and weights"""
    rows, y, weight = [], [], []
    for name, pick in picks.items():
        times, each = TIMES[name]
        rows += [d.rows(pick, k + 1, 1.0 if k else 0.0) for k in range(times)]
        y += [d.digit[pick]] * times
        weight.append(np.full(len(pick) * times, each))
    return np.concatenate(rows), np.concatenate(y), np.concatenate(weight)


def show(rows):
    """digits beside each other as text"""
    return "\n".join("  ".join(format(int(r[i]), "016b").replace("0", ".").replace("1", "#") for r in rows) for i in range(16))
