#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns bits of many frames into lines send, reply, check and parity of our language"""

from checks import Crc, Sums, crc_of, divisor, lefts, starts, sums_of
from cut import Plan, Range, cut_anew, settle
from rule import Side, Unknown, added, columns, counted, links, number, parted, recalled, tails, unparity, WIDE
import turned


class Found:
    """what was found, and how many bits nothing explains, fewer are better"""

    def __init__(self, send, reply, check, odd, low, moved, free, checks, loose):
        self.send, self.reply, self.check, self.odd, self.low, self.moved, self.free = send, reply, check, odd, low, moved, free
        self.checks = checks            # how many of both directions have a check
        self.loose, self.sure = loose, False    # columns a rule is missing for, and if checks cover all that moves
        self.done = False               # is there nothing left which a check could explain
        self.back = 0                   # how many bits a lead has to give back

    @property
    def rank(self):
        return self.free, -self.checks

    def lines(self):
        out = [f"order   {'low' if self.low else 'high'}"]
        if self.odd is not None:
            out.append(f"parity  {'odd' if self.odd else 'even'}")
        out.append("send    " + " ".join(map(str, self.send)))
        if self.reply:
            out.append("reply   " + " ".join(["after {after}", *map(str, self.reply)]))
        if self.check:
            out.append("check   " + self.check)
        return out


CRCS, SUMS, TURNED = 0, 1, 2            # a crc in order of a line, a sum or an xor, a crc which takes each field from its other end


def varied(rows):
    return len(set(rows)) > 1


def crc_for(ask, say, step, ones, sizes):
    """a crc of requests, of answers or of both, returns it, which have it, and how many ones an answer starts earlier"""
    found = [crc_of(s.rows, sizes) for s in (ask, say) if s and varied(s.rows)]
    found = [c for c in found if c]
    if len(found) == 2 and found[0].g != found[1].g and found[0].turned == found[1].turned:
        g = divisor(found[0].g, found[1].g)
        if 8 <= g < 1 << 17 and g & 1:
            found.insert(0, Crc(g, found[0].turned))
    for c in found:
        if c.bits % step:
            continue
        sides = [s for s in (ask, say) if s and varied(s.rows) and min(map(len, s.rows)) >= c.bits
                 and (s.may is None or s.base - c.bits in s.may) and lefts(c, s.rows) is not None]
        while sides:
            for more in range(ones + 1 if say in sides else 1):
                left, fits = {}, True
                for s in sides:
                    for n, v in lefts(c, ["1" * (more if s is say else 0) + r for r in s.rows]).items():
                        fits &= left.setdefault(n, v) == v
                if fits and starts(c, left):
                    return c, sides, more
            sides = sides[:-1]
    return None
