"""same dots as web/number.js makes from strokes of a pen"""

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*args, **_):
        return args[0] if args else lambda f: f

SIZE = 16
LONG = 13.4  # dots from end to end of a path
PEN = 0.9  # radius of our round pen in dots
LEAN = 0.4  # most slant to take out, in dots to a side for each dot up
WIDER = 1.5  # most a narrow drawing gets wider


def flat(strokes):
    """points of all strokes, and lines as places of two points each"""
    points = np.concatenate([np.asarray(s, np.float64) for s in strokes])
    to = np.arange(len(points))
    start, first = np.maximum(to - 1, 0), np.cumsum([0] + [len(s) for s in strokes[:-1]])
    start[first] = first
    return points, np.stack([start, to], 1)


@njit(cache=True)
def part(x):
    return min(1.0, max(0.0, x))


@njit(cache=True)
def upright(points, lines, lean=LEAN, most=WIDER):
    """takes slant out and makes a narrow drawing wider, since a pad may lie tilted, but leaves a single line as it is"""
    p = points.astype(np.float64)
    x0, y0 = p[0, 0], p[0, 1]
    all_ = sx = sy = sxx = sxy = syy = 0.0
    for n in range(len(lines)):
        a, b = lines[n, 0], lines[n, 1]
        ax, ay, bx, by = p[a, 0] - x0, p[a, 1] - y0, p[b, 0] - x0, p[b, 1] - y0
        far = np.sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay))
        all_ += far
        sx += far * (ax + bx) / 2
        sy += far * (ay + by) / 2
        sxx += far * (ax * ax + ax * bx + bx * bx) / 3
        sxy += far * (2 * ax * ay + 2 * bx * by + ax * by + bx * ay) / 6
        syy += far * (ay * ay + ay * by + by * by) / 3
    if all_ == 0:
        return p
    mx, my = sx / all_, sy / all_
    xx, xy, yy = sxx / all_ - mx * mx, sxy / all_ - mx * my, syy / all_ - my * my
    if yy <= 0:
        return p
    # how far ink spreads off one straight line, 0 to 1, a plain 1 has less than 0.003
    long_ = np.sqrt((xx - yy) * (xx - yy) + 4 * xy * xy)
    some = part(((xx + yy - long_) / (xx + yy + long_) - 0.003) / 0.027)
    w, h = p[:, 0].max() - p[:, 0].min(), p[:, 1].max() - p[:, 1].min()
    slope = some * part(2 * h / w - 1 if w > 0 else 1.0) * min(lean, max(-lean, xy / yy))
    for n in range(len(p)):
        p[n, 0] -= slope * (p[n, 1] - y0)
    w = p[:, 0].max() - p[:, 0].min()
    wider = 1 + some * (min(most, max(1.0, np.sqrt(h / w))) - 1) if w > 0 else 1.0
    for n in range(len(p)):
        p[n, 0] *= wider
    return p


@njit(cache=True)
def dots(points, lines, lean=LEAN, most=WIDER):
    """16 rows of 16 dots, leftmost dot is a high bit"""
    p = upright(points, lines, lean, most)
    left, top = p[:, 0].min(), p[:, 1].min()
    w, h = p[:, 0].max() - left, p[:, 1].max() - top
    size = max(w, h)
    scale = LONG / (size if size > 0 else 1.0)
    rows = np.zeros(SIZE, np.uint16)
    # middle of all ink goes to our middle, as far as ink stays inside
    all_ = right = down = 0.0
    for n in range(len(lines)):
        ax, ay, bx, by = p[lines[n, 0], 0], p[lines[n, 0], 1], p[lines[n, 1], 0], p[lines[n, 1], 1]
        far = np.sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay))
        all_ += far
        right += far * ((ax + bx) / 2 - left - w / 2)
        down += far * ((ay + by) / 2 - top - h / 2)
    ox = oy = SIZE / 2
    if all_ > 0:
        mx, my = max(0.0, SIZE / 2 - PEN - w * scale / 2), max(0.0, SIZE / 2 - PEN - h * scale / 2)
        ox += min(mx, max(-mx, -right / all_ * scale))
        oy += min(my, max(-my, -down / all_ * scale))
    for n in range(len(lines)):
        a, b = lines[n, 0], lines[n, 1]
        ax, ay = (p[a, 0] - left - w / 2) * scale + ox, (p[a, 1] - top - h / 2) * scale + oy
        bx, by = (p[b, 0] - left - w / 2) * scale + ox, (p[b, 1] - top - h / 2) * scale + oy
        dx, dy = bx - ax, by - ay
        far = dx * dx + dy * dy
        # no dot further away than this can get ink
        r0, r1 = max(0, int(min(ay, by) - PEN) - 1), min(SIZE, int(max(ay, by) + PEN) + 2)
        c0, c1 = max(0, int(min(ax, bx) - PEN) - 1), min(SIZE, int(max(ax, bx) + PEN) + 2)
        for row in range(r0, r1):
            for col in range(c0, c1):
                x, y = col + 0.5, row + 0.5
                t = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / far)) if far > 0 else 0.0
                u, v = ax + t * dx - x, ay + t * dy - y
                if u * u + v * v <= PEN * PEN:
                    rows[row] |= np.uint16(32768 >> col)
    return rows
