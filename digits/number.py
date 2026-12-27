"""same dots as web/number.js makes from a pen path"""

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*args, **_):
        return args[0] if args else lambda f: f

SIZE = 16
LONG = 13.0
PEN = 1.15


@njit(cache=True)
def dots(points, lines):
    """16 rows of 16 dots, leftmost dot is a high bit, lines hold places of two points each"""
    left = right = float(points[0, 0])
    top = low = float(points[0, 1])
    for i in range(len(points)):
        x, y = float(points[i, 0]), float(points[i, 1])
        left, right, top, low = min(left, x), max(right, x), min(top, y), max(low, y)
    w, h = right - left, low - top
    long = max(w, h)
    scale = LONG / (long if long > 0 else 1.0)
    rows = np.zeros(SIZE, np.uint16)
    for n in range(len(lines)):
        a, b = lines[n, 0], lines[n, 1]
        ax, ay = (float(points[a, 0]) - left - w / 2) * scale + SIZE / 2, (float(points[a, 1]) - top - h / 2) * scale + SIZE / 2
        bx, by = (float(points[b, 0]) - left - w / 2) * scale + SIZE / 2, (float(points[b, 1]) - top - h / 2) * scale + SIZE / 2
        dx, dy = bx - ax, by - ay
        all_ = dx * dx + dy * dy
        # no dot further away than this can get ink
        r0, r1 = max(0, int(min(ay, by) - PEN) - 1), min(SIZE, int(max(ay, by) + PEN) + 2)
        c0, c1 = max(0, int(min(ax, bx) - PEN) - 1), min(SIZE, int(max(ax, bx) + PEN) + 2)
        for row in range(r0, r1):
            for col in range(c0, c1):
                x, y = col + 0.5, row + 0.5
                t = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / all_)) if all_ > 0 else 0.0
                u, v = ax + t * dx - x, ay + t * dy - y
                if u * u + v * v <= PEN * PEN:
                    rows[row] |= np.uint16(32768 >> col)
    return rows
