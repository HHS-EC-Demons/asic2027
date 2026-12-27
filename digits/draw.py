"""draws digits of data.py as dots, as they are or bent like a hurried hand with a mouse would"""

import math

import numpy as np
from numba import njit, prange

from number import LONG, PEN, dots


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


@njit(cache=True, parallel=True)
def draw(points, lines, point_at, line_at, paths, pick, seed, strength, long, pen, mid):
    """rows of dots for each picked digit"""
    out = np.zeros((len(pick), 16), np.uint16)
    for k in prange(len(pick)):
        i = pick[k]
        p, s = points[point_at[i]:point_at[i + 1]], lines[line_at[i]:line_at[i + 1]]
        if strength > 0:
            np.random.seed(seed * 1000003 + k)
            q, t = bend(p, s, paths[i], strength)
            out[k] = dots(q, t, long, pen, mid)
        else:
            out[k] = dots(p, s, long, pen, mid)
    return out


class Digits:
    long, pen, mid = LONG, PEN, 0.0

    def __init__(self, path):
        d = np.load(path)
        self.names = list(d["names"])
        self.set, self.digit, self.writer = d["set"], d["digit"].astype(np.int64), d["writer"]
        self.points, self.lines = d["points"], d["lines"]
        self.point_at = np.concatenate([[0], np.cumsum(d["point_n"])]).astype(np.int64)
        self.line_at = np.concatenate([[0], np.cumsum(d["line_n"])]).astype(np.int64)
        self.paths = np.array([not n.startswith("mnist") for n in self.names])[self.set]

    def of(self, name):
        return np.nonzero(self.set == self.names.index(name))[0]

    def rows(self, pick, seed=0, strength=0.0):
        return draw(self.points, self.lines, self.point_at, self.line_at, self.paths, np.asarray(pick, np.int64), seed, float(strength), self.long, self.pen, self.mid)


TIMES = (("mnist", 5, 1.0), ("pen", 30, 1.5), ("uji", 100, 1.5))


def sets(d):
    """places of digits to fit with, and of others to choose with"""
    uji, web, mnist, pen = d.of("uji"), d.of("web"), d.of("mnist"), d.of("pen")
    fit = {"mnist": mnist[:50000], "pen": pen[:6000], "uji": uji[d.writer[uji] < 30]}
    val = {"mnist": mnist[50000:], "pen": pen[6000:], "uji": uji[(d.writer[uji] >= 30) & (d.writer[uji] < 40)], "web": web[d.writer[web] % 2 == 0]}
    return fit, val


def drawn(d, times=TIMES):
    """rows of dots to fit with, digits and weights, then tests by name"""
    fit, val = sets(d)
    rows = np.concatenate([d.rows(fit[name], k + 1, 1.0 if k else 0.0) for name, n, _ in times for k in range(n)])
    y = np.concatenate([d.digit[fit[name]] for name, n, _ in times for _ in range(n)])
    w = np.concatenate([np.full(len(fit[name]) * n, weight) for name, n, weight in times])
    return rows, y, w, {f"{n}{' bent' if s else ''}": (d.rows(p, 99, s), d.digit[p]) for n, p in val.items() for s in (0, 1)}


def show(rows):
    """digits beside each other as text"""
    return "\n".join("  ".join(format(int(r[i]), "016b").replace("0", ".").replace("1", "#") for r in rows) for i in range(16))
