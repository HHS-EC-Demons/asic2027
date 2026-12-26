# SPDX-License-Identifier: Apache-2.0
"""records every level change on one wire, in ps, so a test can measure it afterwards"""

from bisect import bisect_right

from cocotb.triggers import First
from cocotb.utils import get_sim_time


class Line:
    def __init__(self, level, *signals):
        self.level, self.signals = level, signals
        self.times, self.levels = [0], [level()]

    async def run(self):
        while True:
            await First(*(s.value_change for s in self.signals))
            self.note()

    def note(self):
        t, v = get_sim_time("ps"), self.level()
        if t == self.times[-1]:
            self.levels[-1] = v
        elif v != self.levels[-1]:
            self.times.append(t)
            self.levels.append(v)

    def at(self, t):
        return self.levels[bisect_right(self.times, t) - 1]

    def after(self, t, level):
        """time of next change to a level, or None"""
        for i in range(bisect_right(self.times, t), len(self.times)):
            if self.levels[i] == level and self.levels[i - 1] != level:
                return self.times[i]
        return None

    def between(self, a, b):
        return self.times[bisect_right(self.times, a):bisect_right(self.times, b)]
