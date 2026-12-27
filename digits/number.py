"""same dots as web/number.js makes from a pen path"""

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*args, **_):
        return args[0] if args else lambda f: f

SIZE = 16
LONG = 13.4
PEN = 0.9


def flat(strokes):
    """points of all strokes, and lines as places of two points each"""
    points = np.concatenate([np.asarray(s, np.float64) for s in strokes])
    to = np.arange(len(points))
    start, first = np.maximum(to - 1, 0), np.cumsum([0] + [len(s) for s in strokes[:-1]])
    start[first] = first
    return points, np.stack([start, to], 1)


@njit(cache=True)
def upright(points, lines, lean, even, most=1.5):
    """takes some slant out, and makes narrow drawings a little wider"""
    p = points.astype(np.float64)
    if len(p) < 2:
        return p
    all_ = sx = sy = sxy = syy = 0.0
    for n in range(len(lines)):
        a, b = lines[n, 0], lines[n, 1]
        ax, ay, bx, by = p[a, 0] - p[0, 0], p[a, 1] - p[0, 1], p[b, 0] - p[0, 0], p[b, 1] - p[0, 1]
        far = ((bx - ax) * (bx - ax) + (by - ay) * (by - ay)) ** 0.5
        all_ += far
        sx += far * (ax + bx) / 2
        sy += far * (ay + by) / 2
        sxy += far * (2 * ax * ay + 2 * bx * by + ax * by + bx * ay) / 6
        syy += far * (ay * ay + ay * by + by * by) / 3
    if all_ <= 0:
        return p
    high = syy / all_ - (sy / all_) ** 2
    w, h = p[:, 0].max() - p[:, 0].min(), p[:, 1].max() - p[:, 1].min()
    if lean > 0 and h > w / 2 and high > 0:
        slope = min(0.7, max(-0.7, lean * (sxy / all_ - sx * sy / all_ / all_) / high))
        p[:, 0] -= slope * (p[:, 1] - p[0, 1])
        w = p[:, 0].max() - p[:, 0].min()
    if even < 1 and 0 < w < h:
        p[:, 0] *= min(most, (w / h) ** (even - 1))
    return p


@njit(cache=True)
def dots(points, lines, long_=LONG, pen=PEN, mid=1.0):
    """16 rows of 16 dots, leftmost dot is a high bit, lines hold places of two points each"""
    left = right = float(points[0, 0])
    top = low = float(points[0, 1])
    for i in range(len(points)):
        x, y = float(points[i, 0]), float(points[i, 1])
        left, right, top, low = min(left, x), max(right, x), min(top, y), max(low, y)
    w, h = right - left, low - top
    size = max(w, h)
    scale = long_ / (size if size > 0 else 1.0)
    rows = np.zeros(SIZE, np.uint16)
    # middle of ink instead of middle of a box around, as far as ink stays inside
    ox = oy = all_ = 0.0
    if mid > 0:
        for n in range(len(lines)):
            a, b = lines[n, 0], lines[n, 1]
            ax, ay, bx, by = float(points[a, 0]), float(points[a, 1]), float(points[b, 0]), float(points[b, 1])
            far = ((bx - ax) * (bx - ax) + (by - ay) * (by - ay)) ** 0.5
            ox += far * ((ax + bx) / 2 - left - w / 2)
            oy += far * ((ay + by) / 2 - top - h / 2)
            all_ += far
        if all_ > 0:
            rx, ry = max(0.0, SIZE / 2 - pen - w * scale / 2), max(0.0, SIZE / 2 - pen - h * scale / 2)
            ox = min(rx, max(-rx, -ox / all_ * scale * mid))
            oy = min(ry, max(-ry, -oy / all_ * scale * mid))
    for n in range(len(lines)):
        a, b = lines[n, 0], lines[n, 1]
        ax, ay = (float(points[a, 0]) - left - w / 2) * scale + SIZE / 2 + ox, (float(points[a, 1]) - top - h / 2) * scale + SIZE / 2 + oy
        bx, by = (float(points[b, 0]) - left - w / 2) * scale + SIZE / 2 + ox, (float(points[b, 1]) - top - h / 2) * scale + SIZE / 2 + oy
        dx, dy = bx - ax, by - ay
        all_ = dx * dx + dy * dy
        # no dot further away than this can get ink
        r0, r1 = max(0, int(min(ay, by) - pen) - 1), min(SIZE, int(max(ay, by) + pen) + 2)
        c0, c1 = max(0, int(min(ax, bx) - pen) - 1), min(SIZE, int(max(ax, bx) + pen) + 2)
        for row in range(r0, r1):
            for col in range(c0, c1):
                x, y = col + 0.5, row + 0.5
                t = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / all_)) if all_ > 0 else 0.0
                u, v = ax + t * dx - x, ay + t * dy - y
                if u * u + v * v <= pen * pen:
                    rows[row] |= np.uint16(32768 >> col)
    return rows
