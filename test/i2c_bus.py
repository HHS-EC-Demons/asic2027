# SPDX-License-Identifier: Apache-2.0
"""outside i2c parts on open drain wires, scl 2, sda 3, with limits from the i2c bus specification"""

from cocotb.triggers import First, Timer

from board import now

SCL, SDA = 2, 3

# ns, low, high, start hold, start setup, stop setup, free time, data setup, longest wait for data
LIMITS = {
    100: (4700, 4000, 4000, 4700, 4000, 4700, 250, 3450),
    400: (1300, 600, 600, 600, 600, 1300, 100, 900),
    1000: (500, 260, 260, 260, 260, 500, 50, 450),
}


def crc8(data):
    """smbus packet error check, x8 + x2 + x + 1"""
    c = 0
    for v in data:
        c ^= v
        for _ in range(8):
            c = (c << 1 ^ 0x07 if c & 0x80 else c << 1) & 0xFF
    return c


class Start(Exception):
    pass


class Stop(Exception):
    pass


class Lost(Exception):
    pass


class Watcher:
    """checks every edge against a speed class and keeps each transfer as (byte, ack) pairs"""

    def __init__(self, board, khz):
        self.b, self.khz = board, khz
        self.log = []
        self.fastest = 10**12

    async def run(self):
        b = self.b
        low, high, hold, setup, stop, free, data, valid = [v * 1000 for v in LIMITS[self.khz]]
        up = down = begun = ended = -10**12
        moved = -10**12
        bits, busy = [], False
        while True:
            await First(b.moved[SCL].wait(), b.moved[SDA].wait())
            t, c, d = now(), b.level[SCL], b.level[SDA]
            assert (b.since[SCL] == t) != (b.since[SDA] == t), "scl and sda moved together"
            if b.since[SDA] == t:
                moved = t
                if not c:
                    assert t - down <= valid, "data came too late after scl fell"
                    continue
                if d:
                    assert t - up >= stop, "stop setup"
                    ended, busy = t, False
                else:
                    if busy:
                        assert t - up >= setup, "start setup"
                    else:
                        assert t - ended >= free, "bus free time"
                    begun, busy, bits = t, True, []
                    self.log.append([])
            elif c:
                assert t - down >= low, f"scl low for {t - down} ps"
                assert t - moved >= data, "data setup"
                if up > begun:
                    self.fastest = min(self.fastest, t - up)
                up = t
                bits.append(d)
                if len(bits) == 9:
                    v = int("".join(map(str, bits[:8])), 2)
                    self.log[-1].append((v, 1 - bits[8]))
                    bits = []
            else:
                down = t
                assert t - max(up, begun) >= (hold if begun > up else high), "scl high too short"

    def clean(self):
        assert self.fastest >= 1e9 / self.khz * 0.999, "scl is too fast"
        assert not self.b.clashes, "something drove a wire high"
