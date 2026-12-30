#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""reads words of our recorder into level changes of four wires, a new line starts where it lost some

bits 15 to 12 of a word are levels, bits 10 to 0 are clocks since a word before, times 64 if bit 11 is set
"""

from bisect import bisect_left

AWAY = 15               # levels of ui0 to ui3, a pair of words for a look there and back marks a place
BACK = 5                # clocks such a look takes at most
APART = 1 << 20         # clocks between two lines, nobody knows how many
WIRES = 4
FULL = 511              # changes a tape holds
READ = 214              # clocks a host takes for a word, with a look now and then
LATE = 3000             # clocks until a host sets a mark and looks again


class Window:
    """a time without a hole, each wire is a list of clocks and levels, first of these is how it was at start"""

    def __init__(self, start, levels):
        self.start = self.end = start
        self.clocks = []                # of each word
        self.wires = [[(start, levels >> i & 1)] for i in range(WIRES)]

    def put(self, clock, levels):
        self.clocks.append(clock)
        for i, wire in enumerate(self.wires):
            if levels >> i & 1 != wire[-1][1]:
                wire.append((clock, levels >> i & 1))

    def changes(self, wire, start, end):
        """how often a wire moves in this time"""
        edges = self.wires[wire]
        return bisect_left(edges, (end,)) - bisect_left(edges, (start,))


def split(word):
    """levels and clocks, a long time is known to 64 clocks only"""
    clocks = word & 0x7FF
    return word >> 12, clocks * 64 + 32 if word & 0x800 else clocks


def windows(lines):
    out, now = [], 0
    for line in lines:
        words = [split(int(w, 16)) for w in line.split()]
        if len(words) < 3:
            continue
        now += APART
        w = Window(now, words[0][0])
        i = 1
        while i < len(words) - 1:       # a last word may belong to such a look
            levels, clocks = words[i]
            now += clocks
            if levels == AWAY and words[i + 1][1] < BACK and words[i + 1][0] == words[i - 1][0]:
                now += words[i + 1][1]
                levels = words[i + 1][0]
                i += 1
            w.put(now, levels)
            i += 1
        w.end = now
        out.append(w)
    return out


def whole(windows):
    """how many changes in a row we hear at this pace, or nothing if there is no limit

    a host reads while our tape goes on, and lets it stop once too many words wait"""
    paces = sorted(b - a for w in windows for a, b in zip(w.clocks[::64], w.clocks[64::64]))
    if len(windows) < 2 or not paces:
        return None
    pace = paces[len(paces) // 4] / 64
    if pace >= READ:
        return None
    wait = max(0, ((FULL - 64) * pace / 1.1 - LATE) / READ)
    return FULL + wait / (1 - pace / READ)
