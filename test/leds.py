# SPDX-License-Identifier: Apache-2.0
"""outside led strips and led controllers, times in us from their data sheets"""

from pulse import us

# typical high and low of a 0, high and low of a 1, all within 0.15, then least latch time
KINDS = {"ws2812b": ((0.40, 0.85), (0.80, 0.45), 50), "sk6812": ((0.30, 0.90), (0.60, 0.60), 80)}
SPREAD = 0.15


def decode(trace, kind):
    """frames a strip would latch, as lists of bits, each edge checked against its limits"""
    zero, one, latch = KINDS[kind]
    highs = trace.pulses(1)
    frames, bits = [], []
    for (t, w), (after, _) in zip(highs, highs[1:] + [(1e9, 0)]):
        fits = [i for i, b in enumerate((zero, one)) if abs(w - b[0]) <= SPREAD]
        assert len(fits) == 1, f"high for {w:.3f} us at {t}"
        bits.append(fits[0])
        low = after - t - w
        if low >= latch:
            frames.append(bits)
            bits = []
        else:
            want = (zero, one)[fits[0]][1]
            assert abs(low - want) <= SPREAD, f"low for {low:.3f} us at {t}, wanted {want}"
    return frames


def to_bits(data):
    return [b >> i & 1 for b in data for i in reversed(range(8))]


def to_bytes(bits):
    assert len(bits) % 8 == 0
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


async def send(put, bits, kind="ws2812b", high=0, low=0, latch=None):
    """high and low move every edge by up to 0.15"""
    zero, one, rest = KINDS[kind]
    for b in bits:
        h, l = (zero, one)[b]
        put(1)
        await us(h + high)
        put(0)
        await us(l + low)
    await us(rest if latch is None else latch)
