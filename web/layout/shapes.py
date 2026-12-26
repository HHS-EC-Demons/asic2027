"""reads transistors and metal of cells from a gds file as plain boxes, in units of 5 nanometres"""

import struct
from collections import defaultdict

LAYERS = {(1, 0): "active", (5, 0): "gate", (6, 0): "contact", (8, 0): "metal"}


def cells(path):
    """polygons of every cell by layer"""
    data = open(path, "rb").read()
    out, cell, layer, at, scale = {}, None, None, 0, 1
    while at + 4 <= len(data):
        size, kind = struct.unpack(">HH", data[at : at + 4])
        if size < 4:
            break
        body = data[at + 4 : at + size]
        at += size
        if kind == 0x0305:  # units, how many metres one step is
            sign = body[8]
            step = int.from_bytes(body[9:16], "big") / 2**56 * 16.0 ** ((sign & 127) - 64)
            scale = step / 5e-9
        elif kind == 0x0606:
            cell = out[body.rstrip(b"\0").decode()] = defaultdict(list)
        elif kind == 0x0D02:
            layer = struct.unpack(">h", body)[0]
        elif kind == 0x0E02:
            layer = layer, struct.unpack(">h", body)[0]
        elif kind == 0x1003 and layer in LAYERS and cell is not None:
            xy = struct.unpack(f">{len(body) // 4}i", body)
            cell[LAYERS[layer]].append([(round(x * scale), round(y * scale)) for x, y in zip(xy[::2], xy[1::2])])
    return out


def boxes(polygon):
    """cuts a polygon with square corners into boxes"""
    ys = sorted({y for _, y in polygon})
    sides = [(a[0], min(a[1], b[1]), max(a[1], b[1])) for a, b in zip(polygon, polygon[1:]) if a[0] == b[0] and a[1] != b[1]]
    out = []
    for low, high in zip(ys, ys[1:]):
        xs = sorted(x for x, y0, y1 in sides if y0 <= low and y1 >= high)
        for x0, x1 in zip(xs[::2], xs[1::2]):
            for i, (a0, b0, a1, b1) in enumerate(out):
                if (a0, a1, b1) == (x0, x1, low):
                    out[i] = a0, b0, a1, high
                    break
            else:
                out.append((x0, low, x1, high))
    return out


def meets(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def describe(polygons, pins):
    """boxes of a cell as layer, place and pin, a gate belongs to whatever pin its contacts reach

    pins maps a name to boxes of its metal
    """
    names = list(pins)
    metal = [boxes(p) for p in polygons["metal"]]
    owner = [next((n for n in names for a in part for b in pins[n] if meets(a, b)), None) for part in metal]
    dots = [b for p in polygons["contact"] for b in boxes(p)]
    out = []
    for part, name in zip(metal, owner):
        out += [("metal", *b, name) for b in part]
    for p in polygons["gate"]:
        part = boxes(p)
        name = None
        for dot in dots:
            if any(meets(dot, b) for b in part):
                name = next((n for m, n in zip(metal, owner) if any(meets(dot, b) for b in m)), None)
        out += [("gate", *b, name) for b in part]
    out += [("contact", *b, None) for b in dots]
    out += [("active", *b, None) for p in polygons["active"] for b in boxes(p)]
    return out
