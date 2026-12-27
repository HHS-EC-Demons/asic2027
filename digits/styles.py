"""own ways to write each digit, since public sets hold few with a flag, a foot or two rings"""

import math

import numpy as np

# from 0 to 1 with y down, a ring has a middle, half its size, then start and turn in degrees
WAYS = """
0 ring .5 .5 .22 .45 -90 360
0 ring .5 .5 .45 .45 -90 360
0 ring .5 .5 .35 .45 -60 310
0 ring .5 .5 .33 .45 -80 395
0 ring .5 .5 .33 .45 -100 -375
0 ring .5 .5 .33 .45 -90 360 line .75 .1 .25 .9
0 curve .6 .05 .35 .15 .2 .5 .25 .85 .45 .95 .7 .8 .82 .45 .78 .15 .6 .05
1 line .5 .05 .5 .95
1 line .65 .05 .4 .95
1 line .42 .05 .55 .95
1 line .35 .2 .52 .05 .52 .95
1 line .3 .28 .54 .05 .54 .95
1 line .22 .4 .55 .05 .55 .95
1 line .4 .25 .6 .05 .45 .95
1 line .5 .05 .5 .95 line .3 .95 .7 .95
1 line .35 .22 .5 .05 .5 .95 line .28 .95 .72 .95
1 line .25 .35 .52 .05 .52 .95 line .2 .95 .82 .95
1 line .5 .05 .5 .95 line .32 .05 .68 .05 line .3 .95 .7 .95
2 curve .22 .28 .35 .08 .6 .08 .72 .28 .55 .55 .22 .92 line .22 .92 .8 .92
2 line .2 .1 .75 .1 .2 .92 .8 .92
2 curve .2 .25 .4 .06 .68 .12 .7 .35 .45 .7 .2 .9 .2 .75 .38 .78 .6 .92 .85 .85
2 curve .15 .35 .4 .1 .75 .2 .65 .5 .15 .85 .5 .82 .95 .88
3 curve .22 .15 .5 .05 .72 .2 .6 .42 .4 .48 .65 .52 .78 .72 .55 .93 .2 .85
3 line .2 .07 .75 .07 .45 .4 curve .45 .4 .72 .5 .75 .75 .5 .95 .2 .85
3 curve .2 .12 .55 .05 .7 .22 .5 .42 .38 .45 .45 .38 .55 .47 .75 .65 .6 .92 .2 .9
3 line .2 .1 .7 .2 .35 .48 .75 .7 .2 .92
4 line .25 .05 .2 .55 .8 .55 line .65 .15 .65 .95
4 line .62 .95 .62 .05 .15 .65 .85 .65
4 line .55 .05 .15 .62 .88 .62 line .6 .35 .6 .95
4 curve .2 .05 .2 .4 .4 .52 .7 .45 line .72 .05 .7 .95
4 line .2 .1 .2 .5 .75 .5 line .75 .1 .75 .95
5 curve .3 .08 .27 .45 .5 .38 .75 .55 .7 .85 .45 .95 .2 .87 line .3 .08 .78 .08
5 line .75 .07 .3 .07 .27 .42 curve .27 .42 .55 .38 .77 .6 .65 .88 .4 .95 .18 .85
5 curve .75 .1 .45 .05 .28 .22 .4 .42 .65 .52 .75 .72 .55 .93 .2 .88
5 line .75 .07 .25 .07 .25 .45 .7 .45 .72 .9 .2 .92
6 curve .65 .05 .4 .3 .25 .65 .4 .93 .68 .85 .7 .62 .5 .52 .28 .68
6 curve .72 .12 .5 .05 .28 .3 .22 .65 .4 .95 .7 .88 .76 .65 .55 .5 .25 .62
6 curve .55 .03 .35 .35 .27 .7 .4 .95 .6 .9 .62 .72 .45 .66 .3 .78
6 curve .6 .05 .3 .2 .15 .6 .35 .95 .75 .9 .8 .55 .5 .4 .2 .55
7 line .2 .08 .78 .08 .42 .95
7 line .2 .08 .78 .08 .42 .95 line .35 .5 .75 .5
7 line .2 .22 .2 .08 .78 .08 .45 .95
7 line .25 .08 .75 .08 .7 .95
7 line .2 .2 .2 .08 .78 .08 .42 .95 line .35 .52 .72 .48
7 curve .2 .1 .5 .12 .78 .07 .6 .4 .45 .95
8 curve .7 .2 .5 .05 .3 .18 .4 .42 .65 .58 .72 .82 .5 .95 .28 .82 .35 .58 .6 .42 .7 .2
8 ring .5 .27 .2 .22 -90 360 ring .5 .72 .26 .23 -90 360
8 ring .5 .22 .16 .17 90 360 ring .5 .68 .28 .28 -90 360
8 curve .72 .15 .45 .05 .3 .25 .55 .48 .75 .72 .5 .95 .27 .78 .45 .5 .72 .25
9 ring .47 .3 .24 .24 0 -360 line .71 .28 .68 .95
9 curve .7 .25 .5 .06 .27 .22 .35 .45 .6 .42 .71 .22 .72 .6 .6 .9 .3 .92
9 curve .72 .22 .52 .05 .28 .22 .35 .45 .62 .4 .72 .18 .65 .55 .5 .95
9 ring .48 .3 .24 .24 0 -360 curve .72 .12 .73 .55 .68 .88 .45 .95 .25 .85
9 ring .5 .22 .18 .18 0 -360 line .68 .22 .62 .95
"""
LEANING = """
1 line .8 .05 .3 .95
1 line .3 .05 .65 .95
1 line .45 .3 .78 .05 .4 .95
1 line .6 .2 .8 .05 .35 .95
7 line .35 .08 .95 .08 .25 .95
7 line .3 .1 .9 .05 .2 .95
7 line .35 .08 .95 .08 .3 .95 line .4 .5 .8 .45
4 line .8 .05 .1 .7 .95 .7 line .7 .4 .55 .95
4 line .7 .95 .8 .05 .1 .68 .95 .68
4 line .6 .05 .1 .6 .9 .6 line .7 .35 .5 .95
"""


def path(kind, v):
    """points of one stroke"""
    if kind == "ring":
        x, y, wide, high, start, turn = v
        at = np.radians(start + turn * np.arange(25) / 24)
        return np.stack([x + wide * np.cos(at), y + high * np.sin(at)], 1)
    p = v.reshape(-1, 2)
    t = np.arange(1, 9)[:, None] / 8
    ends = np.concatenate([p[:1], p, p[-1:]])
    out = [p[:1]]
    for a, b, c, d in zip(ends, p, p[1:], ends[3:]):
        out.append(b + t * (c - b) if kind == "line" else
                   b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))))
    return np.concatenate(out)


def ways(text, copies, seed):
    """digits with strokes, each copy differs a little"""
    rnd = np.random.default_rng(seed)
    for line in text.split("\n"):
        digit, *parts = line.split() or [None]
        if digit is None:
            continue
        begin = [i for i, w in enumerate(parts) if w.isalpha()] + [len(parts)]
        for _ in range(copies):
            strokes = []
            for a, b in zip(begin, begin[1:]):
                v = np.array(parts[a + 1:b], float)
                strokes.append(path(parts[a], v + rnd.normal(0, 0.025, len(v)) * np.where(np.abs(v) > 1, 300, 1)))
            yield int(digit), strokes
