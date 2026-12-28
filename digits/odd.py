"""drawings which are no single digit, scribbles and signs of our own and digits side by side"""

import re

import numpy as np

from number import flat
from styles import ways

# letters and symbols which many people write like a digit, these prove nothing
LIKE = set("O o Q l I i Z z S s B b G q g y | / [ ] ( ) { } ! ' , . ; : ` \\ $ & §".split()) | set(r"""
\o \O \circ \bigcirc \degree \fullmoon \varnothing \emptyset \diameter \theta \Theta \vartheta \ominus \oslash \phi \Phi \odot \circledcirc
\mid \nmid \ell \iota \backslash \setminus \prime \int \cdot \lceil \rceil \lfloor \rfloor \upharpoonright \downharpoonright \wr \mathbb{1} \{ \} \vdots
\pounds \xi \zeta \exists \ni \lightning \S \mathsection \$ \sigma \delta \partial \flat \varsigma \neg \gamma \beta \ss \& \with \wp \mathfrak{g}
""".split())
NEAR = set("C c D J j Y a d e p r T U u V v".split())  # not a digit, but no hurried hand keeps these apart from one


def like(label):
    """whether people may also mean a digit"""
    letter = re.fullmatch(r"\\math\w+\{(.)\}", label)
    return label in LIKE or bool(letter) and letter[1] in LIKE


SIGNS = """
0 curve .5 .3 .35 .1 .12 .25 .2 .55 .5 .92 curve .5 .3 .65 .1 .88 .25 .8 .55 .5 .92
0 line .05 .5 .95 .5 line .65 .25 .95 .5 .65 .75
0 line .95 .5 .05 .5 line .35 .25 .05 .5 .35 .75
0 line .5 .95 .5 .05 line .2 .35 .5 .05 .8 .35
0 line .1 .55 .38 .9 .92 .1
0 line .5 .05 .5 .95 line .05 .5 .95 .5
0 line .1 .1 .9 .9 line .9 .1 .1 .9
0 line .1 .35 .9 .35 line .1 .65 .9 .65
0 line .05 .5 .95 .5
0 curve .3 .25 .5 .05 .72 .25 .5 .5 .5 .68 line .5 .88 .5 .92
0 line .2 .95 .5 .05 .8 .95 .05 .38 .95 .38 .2 .95
0 line .5 .1 .92 .9 .08 .9 .5 .1
0 line .1 .1 .9 .1 .9 .9 .1 .9 .1 .1
0 ring .5 .5 .45 .45 -90 360 line .35 .35 .35 .45 line .65 .35 .65 .45 curve .3 .62 .5 .78 .7 .62
0 line .35 .05 .3 .95 line .7 .05 .65 .95 line .05 .35 .95 .35 line .05 .65 .95 .65
0 line .15 .95 .15 .45 .5 .08 .85 .45 .85 .95 .15 .95
0 curve .02 .5 .2 .3 .4 .7 .6 .3 .8 .7 .98 .5
0 line .1 .1 .45 .9 .9 .05 line .3 .2 .8 .8
0 line .5 .5 .52 .52
0 line .2 .3 .22 .32 line .8 .3 .82 .32 curve .1 .6 .5 1 .9 .6
0 line .1 .1 .45 .9 .9 .05 line .25 .15 .75 .75 line .7 .1 .3 .8
0 line .1 .9 .5 .05 .9 .9 line .28 .55 .72 .55
0 ring .3 .5 .25 .3 -90 360 ring .7 .5 .25 .3 -90 360
0 line .15 .1 .15 .9 line .15 .1 .8 .1 line .15 .5 .65 .5
"""


def signs(copies, seed):
    return [strokes for _, strokes in ways(SIGNS, copies, seed)]


def scribbles(n, seed):
    """strokes of a hand which means nothing"""
    rnd = np.random.default_rng(seed)

    def wander():
        at, way = rnd.random(2), rnd.normal(0, 0.05, 2)
        out = [at]
        for _ in range(rnd.integers(25, 70)):
            way = way * 0.82 + rnd.normal(0, 0.05, 2) - (at - 0.5) * 0.02
            at = at + way
            out.append(at)
        return np.array(out)

    def corners():
        return rnd.random((rnd.integers(6, 12), 2))

    def hatch():
        k = rnd.integers(6, 16)
        t = np.linspace(0, 1, k)
        p = np.stack([t * rnd.uniform(0.6, 1.4), (np.arange(k) % 2) * rnd.uniform(0.5, 1)], 1) + rnd.normal(0, 0.05, (k, 2))
        a = rnd.uniform(0, 2 * np.pi)
        return p @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])

    def loops():
        turns = rnd.uniform(2.2, 6)
        t = np.linspace(0, turns, int(turns * 16))
        r = np.interp(t, np.arange(8), rnd.uniform(0.12, 0.5, 8))
        way = rnd.normal(0, 0.12, 2)
        return np.stack([np.cos(2 * np.pi * t) * r + way[0] * t, np.sin(2 * np.pi * t) * r * rnd.uniform(0.5, 1) + way[1] * t], 1)

    def chord():
        a = rnd.uniform(0, 2 * np.pi)
        b = a + np.pi + rnd.normal(0, 0.6)
        return np.stack([0.5 + 0.5 * np.array([np.cos(a), np.sin(a)]), 0.5 + 0.5 * np.array([np.cos(b), np.sin(b)])]) + rnd.normal(0, 0.05, (2, 2))

    out = []
    for _ in range(n):
        kind = rnd.integers(6)
        if kind < 4:
            some = [(wander, corners, hatch, loops)[kind]() for _ in range(rnd.choice([1, 1, 2, 3]))]
        elif kind == 4:
            some = [chord() for _ in range(rnd.integers(3, 8))]
        else:
            some = [rnd.choice([wander, corners, hatch, loops])(), *(chord() for _ in range(rnd.integers(1, 4)))]
        out.append(some)
    return out


def side(d, picks, most, n, seed):
    """two or more digits or letters beside each other as one drawing, picks holds places of one writer each"""
    rnd = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        points, lines, x, many = [], [], 0.0, 0
        pick = picks[rnd.integers(len(picks))]
        for _ in range(min(most, 2 + rnd.geometric(0.6) - 1)):
            i = rnd.choice(pick)
            p = d.points[d.point_at[i]:d.point_at[i + 1]].astype(np.float64)
            low, size = p.min(0), np.ptp(p, 0)
            p = (p - low) / max(size[1], size[0] * 0.4, 1e-9) * rnd.uniform(0.8, 1.2)
            points.append(p + [x, rnd.normal(0, 0.08)])
            lines.append(d.lines[d.line_at[i]:d.line_at[i + 1]] + many)
            many += len(p)
            x += np.ptp(p[:, 0]) + rnd.uniform(0.05, 0.45)
        out.append((np.concatenate(points), np.concatenate(lines)))
    return out


def own(n, copies, seed):
    return [flat(s) for s in scribbles(n, seed) + signs(copies, seed)]
