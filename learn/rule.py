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


# ---- one direction ----
class Side:
    """all requests or all answers without parity bits, a head, then repeated words, then a check"""

    def __init__(self, rows, each, base, values):
        self.rows, self.each, self.base = rows, each, base
        self.values = values            # how many repeated words each frame has
        self.check = 0                  # bits of a check at its end
        self.may = None                 # places where a field may end, or None for any
        self.must = set()               # and where one has to

    @property
    def head(self):
        return self.base - self.check

    def words(self, e):
        """repeated words of a frame"""
        row, w = self.rows[e], self.each
        return [row[at:at + w] for at in range(self.head, self.head + w * self.values[e], w)]


# ---- parity ----
def even(cols):
    """what bits of a frame add up to in front of each column"""
    out = [0]
    for c in cols:
        out.append(out[-1] ^ c)
    return out


def tiles(cols, every, odd, low, most=1):
    """cuts bits into words with a parity bit each, yields ends of all words, up to `most` ways, best ones first"""
    sums = even(cols)
    want = every if odd else 0
    still = [c in (0, every) for c in cols]
    best = {0: [(0, ())]}
    for b in range(2, len(cols) + 1):
        ways = []
        for a in range(b - 2, max(0, b - WIDE - 1) - 1, -1):
            if a not in best or sums[a] ^ sums[b] != want:
                continue
            moving = [i for i in range(a, b) if not still[i]]
            if moving:
                inside = sum(sums[p] ^ sums[a] in (0, every) for p in range(moving[0] + 1, moving[-1] + 1))
                last = moving[-1] if still[b - 1] else moving[-2] if len(moving) > 1 else a - 1
                high = range(last + 1, b - 1) if low else range(a, moving[0])
                quiet = b - 1 - a - sum(i < b - 1 for i in moving)
                cost = 1 + 6 * inside + 6 * still[b - 1]        # bits which add up to one number end a word
                cost += quiet / 16 if len(high) == quiet and not any(cols[i] for i in high) else 8 * quiet
            else:                       # zeros above a small number belong to it
                cost = 1 if any(cols[a:b]) else 3
            ways += [(c + cost, (*ends, b)) for c, ends in best[a]]
        if ways:
            best[b] = sorted(ways, key=lambda w: w[0])[:most]
    for _, ends in best.get(len(cols), []):
        yield ends


def parted(rows, each, base, values, odd, ends, front="", loose=False):
    """can these frames be words with a parity bit each, returns which of `ends` may be sizes of a check behind these

    `front` stands in front of all frames, `loose` if a first word may have lost some bits"""
    every = (1 << len(rows)) - 1
    sums = even([every * (b == "1") for b in front] + columns(rows, base))
    want, fits = every if odd else 0, {0}
    for b in range(2, len(sums)):
        if any(a in fits and (sums[a] ^ sums[b] == want or loose and a == 0 and sums[b] in (0, every)) for a in range(max(0, b - WIDE - 1), b - 1)):
            fits.add(b)
    out = []
    for end in ends:
        head = base - end
        if len(front) + head in fits and not (each and any(r[at:at + each].count("1") & 1 != odd for r, n in zip(rows, values)
                                                           for at in range(head, head + n * each, each))):
            out.append(end)
    return out


def tails(rows, odd):
    """sizes a last word may have, its parity bit counts too"""
    n = min(18, min(map(len, rows)))
    back = even([sum((r[-1 - i] == "1") << e for e, r in enumerate(rows)) for i in range(n)])
    want = (1 << len(rows)) - 1 if odd else 0
    return [i for i in range(2, n + 1) if back[i] == want and i < 18]


def unparity(rows, each, base, values, odd, tail, low, most=1):
    """takes a parity bit away behind each word, `tail` bits hold a check, yields up to `most` ways to do so"""
    head = base - tail
    if head < 0 or each and any(row[at:at + each].count("1") & 1 != odd for row, n in zip(rows, values)
                                for at in range(head, head + n * each, each)):
        return
    for ends in tiles(columns(rows, head), (1 << len(rows)) - 1, odd, low, most):
        out = []
        for row, n in zip(rows, values):
            cuts = [*ends, *[head + each * (i + 1) for i in range(n)], *([len(row)] if tail else [])]
            out.append("".join(row[a:b - 1] for a, b in zip([0] + cuts, cuts)))
        side = Side(out, max(each - 1, 0), base - len(ends) - (tail > 0), values)
        side.must = {b - i - 1 for i, b in enumerate(ends)} | ({side.base} if tail else set())
        side.may = {0} | side.must
        yield side
