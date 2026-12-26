# SPDX-License-Identifier: Apache-2.0
"""outside n64 and gamecube consoles and pads, times in us"""

from pulse import now, us


async def send(line, data, stop, unit=1.0):
    """1 is low for a quarter of 4 us, 0 for three quarters, stop is low time of last bit"""
    lows = [1 if b >> i & 1 else 3 for b in data for i in reversed(range(8))]
    for low in lows:
        line.pull("far")
        await us(low * unit)
        line.pull("far", False)
        await us((4 - low) * unit)
    line.pull("far")
    await us(stop * unit)
    line.pull("far", False)


async def hear(line, limit=None):
    """bytes and low time of stop bit, or None if nothing comes"""
    await line.wait(1)
    lows, t = [], await line.wait(0, limit)
    if t is None:
        return None
    while t:
        up = await line.wait(1)
        lows.append(up - t)
        last, t = t, await line.wait(0, 6)
        assert t is None or 3.6 <= t - last <= 4.4, f"cell of {t - last:.2f} us"
    bits = "".join("1" if w < 2 else "0" for w in lows[:-1])
    assert all(abs(w - 1) < 0.35 or abs(w - 3) < 0.35 for w in lows[:-1]), f"low times {lows}"
    assert len(bits) % 8 == 0, f"{len(bits)} bits"
    return [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)], lows[-1]


class Pad:
    """answers table maps command bytes to a reply"""

    def __init__(self, line, answers, unit=1.0, delay=3):
        self.line, self.answers, self.unit, self.delay = line, answers, unit, delay
        self.heard = []

    async def run(self):
        while True:
            data, stop = await hear(self.line)
            assert 0.7 <= stop <= 1.3, f"console stop bit of {stop} us"
            self.heard.append(data)
            reply = self.answers.get(tuple(data))
            if reply:
                await us(self.delay)
                await send(self.line, reply, 2, self.unit)
