# SPDX-License-Identifier: Apache-2.0
"""outside hdlc station, written from iso 13239, all timing in ps"""

from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

FLAG = [0, 1, 1, 1, 1, 1, 1, 0]


def fcs(bits):
    r = 0xFFFF
    for b in bits:
        top = r >> 15 ^ b
        r = r << 1 & 0xFFFF
        if top:
            r ^= 0x1021
    return [r >> i & 1 ^ 1 for i in range(15, -1, -1)]


def to_bits(data):
    return [b >> i & 1 for b in data for i in range(8)]


def insert(bits):
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            out.append(0)
            ones = 0
    return out


def frame(data, spoil=False):
    bits = to_bits(data)
    check = fcs(bits)
    if spoil:
        check[3] ^= 1
    return insert(bits + check)


def parse(bits):
    """frames between flags, each as bytes, bad, or abort"""
    out, held, ones, open_ = [], [], 0, False
    for b in bits:
        if b:
            ones += 1
            held.append(1)
            if ones == 7:
                if open_ and len(held) > 7:
                    out.append("abort")
                open_ = False
            continue
        if ones == 6:
            body = held[:-7]        # less zero and six ones of this flag
            if open_ and body:
                good = len(body) >= 32 and len(body) % 8 == 0 and fcs(body[:-16]) == body[-16:]
                out.append([sum(body[i + k] << k for k in range(8))
                            for i in range(0, len(body) - 16, 8)] if good else "bad")
            held, open_ = [], True
        elif ones != 5:
            held.append(0)
        ones = 0
    return out


class Line:
    """serial data with or without a clock wire beside it"""

    def __init__(self, data, clock=None, rate=1e6, nrzi=False):
        self.data, self.clock, self.nrzi = data, clock, nrzi
        self.bit = round(1e12 / rate)
        self.at = 1

    async def send(self, bits):
        for b in bits:
            self.at = self.at ^ (1 - b) if self.nrzi else b
            if self.clock:
                self.clock(0)
            self.data(self.at)
            await Timer(self.bit // 2, "ps")
            if self.clock:
                self.clock(1)
            await Timer(self.bit - self.bit // 2, "ps")


async def record(signal, bit, ps):
    """times and levels of one output bit"""
    end = get_sim_time("ps") + ps
    out = [(0, int(signal.value) >> bit & 1)]
    while get_sim_time("ps") < end:
        await signal.value_change
        now = get_sim_time("ps")
        await Timer(1, "ps")        # let all bits settle
        v = int(signal.value) >> bit & 1
        if v != out[-1][1]:
            out.append((now, v))
    return out


def unwrap(levels, nrzi):
    if not nrzi:
        return levels
    return [int(a == b) for a, b in zip(levels, levels[1:])]


def with_clock(data, clock, setup, hold):
    """sample data on each rising clock, checks setup and hold in ps"""
    out, i = [], 0
    for t, v in clock[1:]:
        if v:
            while i + 1 < len(data) and data[i + 1][0] <= t:
                i += 1
            assert t - data[i][0] >= setup, "data moved too close to clock"
            if i + 1 < len(data):
                assert data[i + 1][0] - t >= hold, "data did not hold"
            out.append(data[i][1])
    return out


def without_clock(data, bit, jitter):
    """whole bit times between edges"""
    out = []
    for (t0, v), (t1, _) in zip(data[1:], data[2:]):
        n = round((t1 - t0) / bit)
        assert abs(t1 - t0 - n * bit) <= jitter, "edge out of place"
        out += [v] * n
    return out
