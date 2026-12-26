# SPDX-License-Identifier: Apache-2.0
"""outside 10base-t station, written from ieee 802.3 clauses 3, 7 and 14, all timing in ps"""

import random

from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

from bits import crc, to_bits, to_bytes

BT = 100000
PREAMBLE = [1, 0] * 31 + [1, 1]


def packet(data, spoil=0):
    """frame bytes with padding and check sequence"""
    data = list(data) + [0] * (60 - len(data))
    fcs = to_bytes(crc(to_bits(data), 0x04C11DB7, 32))
    fcs[0] ^= spoil
    return data + fcs


class Talker:
    """drives a comparator output, high while td+ is above td-"""

    def __init__(self, line, error=0.0, jitter=0, seed=1):
        self.line, self.jitter = line, jitter
        self.half = BT / 2 * (1 + error)
        self.rng = random.Random(seed)

    async def play(self, halves):
        """one level per half bit, each edge moved by up to jitter"""
        start = get_sim_time("ps")
        last = 0
        for i, v in enumerate(halves + [0]):
            if v != last:
                at = start + i * self.half + self.rng.uniform(-self.jitter, self.jitter) + 1000 + self.jitter
                await Timer(max(1, round(at - get_sim_time("ps"))), "ps")
                self.line(v)
                last = v
        await Timer(1, "ns")

    async def send(self, body, lost=0, cut=None):
        """preamble, body, start of idle, lost drops bits from front of a preamble"""
        halves = []
        for b in (PREAMBLE[lost:] + to_bits(body))[:cut]:
            halves += [1 - b, b]
        await self.play(halves + [1] * 6)

    async def pulse(self):
        await self.play([1, 1])

