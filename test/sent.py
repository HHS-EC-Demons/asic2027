# SPDX-License-Identifier: Apache-2.0
"""outside sent sensor and receiver, after sae j2716"""

from pulse import us


def crc4(nibbles):
    """x4 + x3 + x2 + 1 from seed 5, with four zero bits behind data"""
    r = 5
    for v in nibbles + [0]:
        for i in (3, 2, 1, 0):
            r = r << 1 | v >> i & 1
            if r & 16:
                r ^= 0x1D
    return r


async def send(put, nibbles, tick, pause=0, low=5):
    """sync, then each nibble, ending with a fall that starts next frame or a pause"""
    for ticks in [56] + [12 + n for n in nibbles] + ([pause] if pause else []):
        put(0)
        await us(low * tick)
        put(1)
        await us((ticks - low) * tick)


def words(status, data):
    """how a chip passes six data nibbles"""
    return [status << 12 | data[0] << 8 | data[1] << 4 | data[2],
            data[3] << 8 | data[4] << 4 | data[5]]


def decode(trace, tick):
    """nibbles of each frame, every pulse checked in ticks"""
    lows = trace.pulses(0)
    frames, now = [], None
    for (t, w), (after, _) in zip(lows, lows[1:]):
        assert abs(w / tick - 5) < 0.05, f"low for {w / tick:.2f} ticks"
        n = (after - t) / tick
        if now is None or len(now) == 8:
            if now is not None and abs(n - 56) > 0.1:
                assert 12 <= n <= 768, f"pause of {n:.2f} ticks"
                continue
            assert abs(n - 56) < 0.1, f"sync of {n:.2f} ticks"
            now = []
            frames.append(now)
        else:
            assert abs(n - round(n)) < 0.1 and 12 <= round(n) <= 27, f"nibble of {n:.2f} ticks"
            now.append(round(n) - 12)
    return frames
