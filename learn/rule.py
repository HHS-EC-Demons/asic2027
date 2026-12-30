#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""finds rules in bits of many frames, which bits never change, which count words or check others, and what an answer holds

a row is a frame, a text of 0 and 1 in order of time, without a lead and without stuffed bits
a column is one place of all frames, a number whose bit e stands for frame e
"""

WIDE = 32               # most bits of a field
PLACES = 6              # bits of a place in memory, 64 words of 16 bits
PIECE = 16              # our fields hold no more bits than this if nothing speaks against a cut


class Unknown(Exception):
    """a part which these frames do not tell"""


def number(bits, low):
    return int(bits[::-1] if low else bits, 2) if bits else 0


def columns(rows, n):
    out = [0] * n
    for e, row in enumerate(rows):
        bit = 1 << e
        for i in range(n):
            if row[i] == "1":
                out[i] |= bit
    return out


# ---- how long a frame is ----
class Count:
    """a field of a request which tells how many words follow"""

    def __init__(self, at, bits, values, each, base):
        self.at, self.bits, self.values = at, bits, values
        self.each, self.base = each, base       # bits for each word and bits without words, of a request and of an answer


def counted(asks, says, low):
    """looks for a number in each request which goes with lengths of both frames, None if all are alike"""
    sizes = [(len(q), len(a)) for q, a in zip(asks, says)]
    if len(set(sizes)) == 1:
        return None
    n = min(len(q) for q in asks)
    every = (1 << len(asks)) - 1
    moves = [c not in (0, every) for c in columns(asks, n)]
    i = 0
    j = max(range(len(sizes)), key=lambda k: abs(sum(sizes[k]) - sum(sizes[0])))
    best = None
    rows = [number(q[:n], low) for q in asks]
    for bits in range(1, 17):
        mask = (1 << bits) - 1
        for at in range(n - bits + 1):
            shift = at if low else n - at - bits
            a, b = rows[i] >> shift & mask, rows[j] >> shift & mask
            if a == b:
                continue
            each, base = [], []
            for side in (0, 1):
                up, over = divmod(sizes[i][side] - sizes[j][side], a - b)
                if over or up < 0:
                    break
                each.append(up)
                base.append(sizes[i][side] - up * a)
            if len(each) < 2:
                continue
            values = [r >> shift & mask for r in rows]
            if any((each[0] * c + base[0], each[1] * c + base[1]) != s for c, s in zip(values, sizes)):
                continue
            rank = sum(moves[at:at + bits]), -bits
            if best is None or rank > best[0]:
                best = rank, Count(at, bits, values, each, base)
    if not best:
        raise Unknown("no field tells how long a frame is")
    return best[1]
