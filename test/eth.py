# SPDX-License-Identifier: Apache-2.0
"""outside 10base-t station, written from ieee 802.3 clauses 3, 7 and 14, all timing in ps"""

import random

import cocotb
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


class Station(Talker):
    """shares a link with our chip in half duplex, so it listens first, and after a crash jams, rests and sends again

    a crash in a preamble waits for its start mark, so each piece has at least 96 bits, 32 of them jam
    """

    def __init__(self, chip, error=0.0, seed=1, slot=512):
        super().__init__(lambda v: chip.set_ui(0, v), error, 0, seed)
        self.chip, self.slot, self.crashes = chip, slot, 0
        self.since, self.free = None, get_sim_time("ps")        # when our chip began, and since when both are quiet
        cocotb.start_soon(self.sense())

    async def sense(self):
        while True:
            await self.chip.dut.uo_out.value_change
            await Timer(SETTLE, "ps")
            on = self.chip.uo(0) != self.chip.uo(1)
            if on and self.since is None:
                self.since = get_sim_time("ps")
            elif not on and self.since is not None:
                self.since, self.free = None, get_sim_time("ps")

    async def rest(self):
        """until both were quiet for 6.4 us, then 3.2 us more whatever happens"""
        while self.since is not None or get_sim_time("ps") - self.free < 64 * BT:
            await Timer(BT, "ps")
        await Timer(32 * BT, "ps")

    async def halves(self, bits, stop):
        """false once our chip sent for 8 bits beside this station"""
        for b in bits:
            for v in (1 - b, b):
                self.line(v)
                await Timer(round(self.half), "ps")
            if stop and self.since is not None and get_sim_time("ps") - self.since > 8 * BT:
                return False
        return True

    async def once(self, body):
        await self.halves(PREAMBLE, False)
        whole = await self.halves(to_bits(body), True)
        if not whole:
            self.crashes += 1
            await self.halves([1, 0] * 16, False)       # so our chip notices too
        self.line(1)
        await Timer(300, "ns")
        self.line(0)
        self.free = get_sim_time("ps")
        return whole

    async def send(self, body, soon=False):
        """gives how many crashes came first"""
        for tries in range(16):
            if tries or not soon:
                await self.rest()
            if await self.once(body):
                return tries
            await Timer(self.rng.randrange(2 ** min(tries + 1, 10)) * self.slot * BT + 1, "ps")
        raise AssertionError("16 crashes in a row")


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


def pieces(log):
    """a log cut where both wires rest, each piece begins and ends with a rest"""
    out, at = [], 0
    for i, (_, v) in enumerate(log):
        if v == 0 and i > at:
            out.append(log[at:i + 1])
            at = i
    return out


def begins(piece):
    """first 64 bits of a piece, read in second halves"""
    start, out = piece[1][0], []
    for k in range(64):
        at = start + (k + 0.75) * BT
        out.append(1 if [v for t, v in piece if t <= at][-1] > 0 else 0)
    return out


def hear_crashed(log):
    """frames in a log beside how many bits each broken one has, which holds a whole preamble and start mark"""
    frames, broken = [], []
    for piece in pieces(log):
        try:
            frames += hear(piece + [(piece[-1][0] + BT, 0)])[0]
        except AssertionError:
            broken.append((piece[-1][0] - piece[1][0]) / BT)
            assert broken[-1] >= 96 and begins(piece) == PREAMBLE, f"a piece of {broken[-1]} bits begins with {begins(piece)}"
    return frames, broken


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
        while idle < len(halves) and halves[-1 - idle] == 1:
            idle += 1
        assert idle < len(halves), f"a pulse of {idle * BT // 2000} ns"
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
