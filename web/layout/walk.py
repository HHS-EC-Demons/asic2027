"""turns wires of one net into moves of a pen that starts at its driver, so each piece is stored once"""

from collections import defaultdict

END, FORK, UP, DOWN, EAST, WEST, NORTH, SOUTH = range(8)
X, Y = 120, 105  # nanometres per step, a quarter of what wires are spaced by


def graph(lines, vias):
    """points of a net, each a layer and a place, and which of them touch"""
    points = defaultdict(set)
    for layer, x0, y0, x1, y1 in lines:
        points[int(layer[-1])] |= {(x0, y0), (x1, y1)}
    for via, x, y in vias:
        low = int(via[3])
        points[low].add((x, y))
        points[low + 1].add((x, y))
    touch = defaultdict(list)

    def join(a, b):
        if a != b and b not in touch[a]:
            touch[a].append(b)
            touch[b].append(a)

    for layer, x0, y0, x1, y1 in lines:
        n = int(layer[-1])
        across = y0 == y1
        low, high = sorted((x0, x1) if across else (y0, y1))
        on = sorted(
            p for p in points[n] if (p[1] == y0 and low <= p[0] <= high if across else p[0] == x0 and low <= p[1] <= high)
        )
        for a, b in zip(on, on[1:]):
            join((n, *a), (n, *b))
    for via, x, y in vias:
        low = int(via[3])
        join((low, x, y), (low + 1, x, y))
    return mend(touch)


def mend(touch):
    """joins parts that meet on a wider patch of metal, by their closest points"""
    left, parts = set(touch), []
    while left:
        part, ends = set(), [next(iter(left))]
        while ends:
            p = ends.pop()
            if p not in part:
                part.add(p)
                ends += touch[p]
        left -= part
        parts.append(part)
    parts.sort(key=len)
    while len(parts) > 1:
        part = parts.pop(0)
        _, a, b, other = min(
            (abs(a[1] - b[1]) + abs(a[2] - b[2]) + 1e6 * (a[0] != b[0]), a, b, i)
            for i, rest in enumerate(parts) for a in part for b in rest
        )
        touch[a].append(b)
        touch[b].append(a)
        parts[other] |= part
    return touch


def length(n):
    """whole wire spacings are even, quarters are odd"""
    n = n // 4 * 2 if n % 4 == 0 else n * 2 + 1
    out = []
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return [*out, n]


def walk(touch, start, moves, steps):
    """follows every wire from a point, returns points it reached"""
    seen, done, forks, at = {start}, set(), [], start
    while True:
        ways = [p for p in touch[at] if (at, p) not in done]
        if not ways:
            moves.append(END)
            if not forks:
                return seen
            at = forks.pop()
            continue
        if len(ways) > 1:
            moves.append(FORK)
            forks.append(at)
        to = ways[0]
        done |= {(at, to), (to, at)}
        if to[0] != at[0]:
            moves.append(UP if to[0] > at[0] else DOWN)
        else:
            dx = round(to[1] / X) - round(at[1] / X)
            dy = round(to[2] / Y) - round(at[2] / Y)
            if dx:
                moves.append(EAST if dx > 0 else WEST)
                steps.extend(length(abs(dx)))
            if dy:
                moves.append(NORTH if dy > 0 else SOUTH)
                steps.extend(length(abs(dy)))
        seen.add(to)
        at = to
