# SPDX-License-Identifier: Apache-2.0
"""outside 10base-t station, written from ieee 802.3 clauses 3, 7 and 14, all timing in ps"""

import random

from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

from bits import crc, to_bits, to_bytes
from chip import SETTLE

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


async def watch(chip, ps):
    """times and levels of both td wires as one difference"""
    now = get_sim_time("ps")
    end = now + ps
    lv = chip.uo(0) - chip.uo(1)
    out = [(now, lv)]
    while now + SETTLE < end:
        await First(chip.dut.uo_out.value_change, Timer(round(end - now - SETTLE), "ps"))
        now = get_sim_time("ps")
        await Timer(SETTLE, "ps")   # let both wires settle
        lv = chip.uo(0) - chip.uo(1)
        if out[-1][1] != lv:
            out.append((now, lv))
    return out + [(end, lv)]


def hear(log, spread=1000):
    """frames and link pulses in a log, checked for shape and timing"""
    frames, pulses = [], []
    runs = [(t, t1 - t, v) for (t, v), (t1, _) in zip(log, log[1:])]
    i = 0
    while i < len(runs):
        t, n, v = runs[i]
        if v == 0:
            i += 1
            continue
        if v == 1 and abs(n - BT) <= spread + 7000 and (i + 1 == len(runs) or runs[i + 1][2] == 0):
            pulses.append(t)
            i += 1
            continue
        halves = []
        start = t
        while i < len(runs) and runs[i][2]:
            t, n, v = runs[i]
            k = round(n / (BT / 2))
            drift = t + n - start - (len(halves) + k) * BT / 2
            assert abs(drift) <= spread + 1e-4 * (t - start), f"edge {drift} ps off"
            halves += [int(v > 0)] * k
            i += 1
        # last run is start of idle, high for at least 250 ns
        idle = 0
        while halves[-1 - idle] == 1:
            idle += 1
        body = halves[:len(halves) - idle]
        if len(body) % 2:
            body.append(1)
            idle -= 1
        assert 5 <= idle <= 7, f"start of idle lasts {idle} half bits"
        bits = []
        for a, b in zip(body[::2], body[1::2]):
            assert a != b, "no edge inside a bit"
            bits.append(b)
        assert bits[:64] == PREAMBLE, "bad preamble"
        frames.append((start, start + len(body) * BT // 2, to_bytes(bits[64:])))
        assert len(bits) % 8 == 0
    return frames, pulses
