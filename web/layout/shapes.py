"""reads transistors and metal of cells from a gds file as plain boxes, in units of 5 nanometres"""

import struct
from collections import defaultdict

LAYERS = {(1, 0): "active", (5, 0): "gate", (6, 0): "contact", (8, 0): "metal", (14, 0): "p"}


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
        elif kind == 0x0F03 and layer in LAYERS:
            raise SystemExit("a cell draws paths, teach shapes.py about these")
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


def common(a, b):
    """box both share, or None"""
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None


def without(box, hole):
    """what is left of a box around a hole"""
    if not (c := common(box, hole)):
        return [box]
    x0, y0, x1, y1 = box
    parts = [(x0, y0, c[0], y1), (c[2], y0, x1, y1), (c[0], y0, c[2], c[1]), (c[0], c[3], c[2], y1)]
    return [p for p in parts if p[0] < p[2] and p[1] < p[3]]


def beside(a, b):
    """true if two boxes share a piece of an edge, or more"""
    wide, high = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return wide >= 0 and high >= 0 and wide + high > 0


def describe(polygons, pins):
    """boxes of a cell as layer, place and node, then transistors as place, gate, both sides and p or n

    pins maps a name to boxes of its metal, a node is a pin name or a number
    """
    parts = [(layer, boxes(p)) for layer in ("metal", "gate") for p in polygons[layer]]
    gates = [b for layer, part in parts if layer == "gate" for b in part]
    active = [b for p in polygons["active"] for b in boxes(p)]
    for box in active:  # a gate cuts what lies below into two sides
        left = [box]
        for g in gates:
            left = [piece for one in left for piece in without(one, g)]
        parts += [("active", [piece]) for piece in left]
    dots = [b for p in polygons["contact"] for b in boxes(p)]

    # ---- parts that touch are one node, contacts join metal with what lies below ----
    up = list(range(len(parts)))

    def top(i):
        while up[i] != i:
            i = up[i]
        return i

    for i, (layer, part) in enumerate(parts):
        for j in range(i):
            if parts[j][0] == layer and any(beside(a, b) for a in part for b in parts[j][1]):
                up[top(i)] = top(j)
    under = []
    for dot in dots:
        hit = [i for i, (_, part) in enumerate(parts) if any(common(dot, b) for b in part)]
        for i in hit[1:]:
            up[top(i)] = top(hit[0])
        under.append(hit[0] if hit else None)

    names = {}
    for name, metal in pins.items():
        for i, (layer, part) in enumerate(parts):
            if layer == "metal" and any(meets(a, b) for a in part for b in metal):
                names[top(i)] = name
    node = lambda i: names.setdefault(top(i), len(names))

    # ---- a transistor is where a gate crosses, with one node on each side ----
    p_side = [b for p in polygons["p"] for b in boxes(p)]
    pieces = [(i, part[0]) for i, (layer, part) in enumerate(parts) if layer == "active"]
    fets = []
    for i, (layer, part) in enumerate(parts):
        for g in part if layer == "gate" else ():
            for box in active:
                if not (c := common(g, box)):
                    continue
                sides = [next((node(j) for j, b in pieces if b[x] == c[2 - x] and common((0, b[1], 1, b[3]), (0, c[1], 1, c[3]))), None) for x in (2, 0)]
                if None not in sides:
                    fets.append((c, node(i), *sides, any(common(c, b) for b in p_side)))
    out = [(layer, *b, node(i)) for i, (layer, part) in enumerate(parts) for b in part]
    out += [("contact", *b, node(i) if i is not None else None) for b, i in zip(dots, under)]
    return out, fets


# ---- what transistors compute ----
def settle(fets, known, level):
    """levels of all nodes once a cell is at rest, known maps nodes that never change to 0 or 1

    a node takes a level through transistors that conduct, one cut off from all others keeps what it has
    """
    for _ in range(50):
        reach = {n: 1 << v for n, v in known.items()}
        more = True
        while more:
            more = False
            for _, gate, a, b, p in fets:
                if level.get(gate) != (0 if p else 1):
                    continue
                for s, t in ((a, b), (b, a)):
                    if t not in known and reach.get(s, 0) & ~reach.get(t, 0):
                        reach[t] = reach.get(t, 0) | reach[s]
                        more = True
        new = level | known | {n: r - 1 for n, r in reach.items() if r < 3}
        if new == level:
            return level
        level = new
    raise ValueError("a cell never comes to rest")
