#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""line codes of describe.py, how bits of each go out and come in on our chip"""

from math import ceil

CLK = 60_000_000
LONGEST = 65000         # clocks one delay may last
WINDOW = 60000          # longer waits are cut in parts of this


class Limit(Exception):
    """a protocol our program cannot run, with a reason"""


def delay(clocks, what):
    if clocks > LONGEST:
        raise Limit(f"too slow, {what} lasts {clocks:.0f} clocks and one delay of our chip ends at {LONGEST}")
    return max(2, round(clocks))


def chunks(n, most=16):
    return [most] * (n // most) + [n % most] * (n % most > 0)


def pack(bits, low_first):
    """bits in order of time as a number"""
    return sum(b << (i if low_first else len(bits) - 1 - i) for i, b in enumerate(bits))


class Line:
    """a line code, b collects lines of a program"""

    first = "edge"          # event which starts a frame, or None if a first bit catches it
    level = 1               # shortest level in bits
    late = 0                # clocks from start of a frame to its first edge
    fuzzy = 0               # clocks an end of frame may be off
    want = 0                # inv_in while bits come in
    turned = False          # io holds inverted bits, both ways
    ends = False            # a pause ends a broken frame

    def __init__(self, b, s, hear, talk):
        self.b, self.s, self.hear_on, self.talk_on = b, s, hear, talk
        self.t = CLK / s.rate
        self.T = delay(self.t, "a bit")
        self.low = not s.rest
        self.rest, self.mark = ("d0", "d1") if self.low else ("d1", "d0")
        self.lsb = "lsb" if s.low_first else ""
        self.watch = hear       # shows whether a line rests
        self.setup()

    def setup(self):
        self.whole(self.T, self.t)

    def whole(self, ours, wanted):
        off, most = abs(ours / wanted - 1), self.s.error
        if off > most:
            raise Limit(f"a bit lasts {wanted:.2f} clocks and our chip counts whole ones, "
                        f"which is {off * 100:.2f} percent off where {most * 100:.2f} is allowed")

    def drift(self, bits, whole):
        """how far a sample moves in bits without a level change"""
        off = bits * self.t * self.s.error + whole * abs(self.T - self.t)
        if off > 0.3 * self.t:
            raise Limit(f"a clock error of {self.s.error * 100:.2f} percent moves a sample "
                        f"{off / self.t:.2f} bits in {bits + 0.5:.0f} bits without a level change")
        return 0.3 * self.t - off

    def still(self):
        """bits a frame may stay at rest, within and at its end, 0 if nobody knows"""
        return 1, 1
