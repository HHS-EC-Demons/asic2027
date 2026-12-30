#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells which frame is a request and which one is its answer"""

from rule import Unknown

CLK = 60e6


def middle(values):
    return sorted(values)[len(values) // 2]


def chains(frames):
    """frames which follow each other without a lost one"""
    out = []
    for f in sorted(frames, key=lambda f: (f.window.start, f.start)):
        last = out[-1][-1] if out else None
        if last and last.window is f.window and abs(last.after - f.start) < 2.5 * f.unit:
            out[-1].append(f)
        else:
            out.append([f])
    return out


def framed(roles, frames):
    """a select wire is active during one exchange, returns frames of each"""
    out = []
    for w in roles.windows:
        edges = w.wires[roles.select][1:]
        for (a, v), (b, _) in zip(edges, edges[1:]):
            if v == roles.active:
                inside = [f for f in frames if f.window is w and f.start > a - f.unit and f.end < b + f.unit]
                out.append((sorted(inside, key=lambda f: f.start), a, b))
    return out


def next_edges(roles, frames):
    """clock of a next change on any data wire behind each frame"""
    for f in frames:
        if len(roles.data) == 2:
            other = roles.data[f.wire == roles.data[0]]
            later = [t for t, _ in f.window.wires[other][1:] if t > f.end - f.unit]
            f.after = min([f.after] + later[:1])


def shares(roles, frames):
    """ways to share frames out, each a list of requests with their answers, None for no answer, likely ones first"""
    if len(frames) < 6:
        raise Unknown(f"only {len(frames)} frames were heard as a whole")
    next_edges(roles, frames)
    if roles.select is not None:
        groups = [g for g, _, _ in framed(roles, frames)]
        two = [g for g in groups if len(g) == 2]
        if len(two) >= 0.5 * sum(map(bool, groups)):
            first = [g[0].wire for g in two]
            if len(roles.data) == 2:
                ask = max(set(first), key=first.count)
                two = [g for g in two if g[0].wire == ask != g[1].wire]
            return [[(q, a) for q, a in two]]
        return [[(g[0], None) for g in groups if len(g) == 1]]
    rows = chains(frames)
    if len(roles.data) == 2:
        ways = []
        for ask in roles.data:
            pairs = [(q, a) for row in rows for q, a in zip(row, row[1:]) if q.wire == ask != a.wire]
            if len(pairs) > 3:
                ways.append((max(a.start - q.end for q, a in pairs), pairs))
        return [pairs for _, pairs in sorted(ways, key=lambda w: w[0])]
    out, seen = [], []
    for way in alternate(rows):
        ids = [(id(q), id(a)) for q, a in way]
        if len(way) > 3 and ids not in seen:
            seen.append(ids)
            out.append(way)
    return out + [[(f, None) for f in sorted(frames, key=lambda f: f.start)]]
