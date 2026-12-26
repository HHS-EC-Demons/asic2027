# SPDX-License-Identifier: Apache-2.0
"""outside infrared remotes and receivers, times in us"""

from pulse import now, us

# worst change of a burst by a 38 kHz tsop382 demodulator, minus 5 to plus 6 carrier cycles
SHORTEST, LONGEST = -131, 158


def bursts(trace, khz):
    """start and length of each burst, checking its carrier"""
    period = 1000 / khz
    out = []
    for t, w in trace.pulses(1):
        if out and t - out[-1][1] < 1.5 * period:
            assert abs(t - out[-1][1] - period) < 0.01 * period, "carrier frequency is off"
            assert 0.25 <= out[-1][2] / period <= 0.5, "carrier duty is off"
            out[-1][1:] = [t, w]
        else:
            out.append([t, t, w])
    return [(a, b + period - a) for a, b, _ in out]


def spans(marks):
    """on and off times by turns"""
    out = []
    for (t, w), (after, _) in zip(marks, marks[1:]):
        out += [w, after - t - w]
    return out + [marks[-1][1]]


def check(got, want, khz):
    """bursts are whole carrier cycles, so each edge may be off by one of them"""
    assert len(got) == len(want), f"{len(got)} times, wanted {len(want)}"
    for i, (a, b) in enumerate(zip(got, want)):
        assert abs(a - b) <= 1000 / khz + 0.005 * b, f"time {i} is {a:.0f} us, wanted {b:.0f}"
    a, b = sum(got[:-1]), sum(want[:-1])
    assert abs(a - b) <= 0.005 * b, f"whole frame takes {a:.0f} us, wanted {b:.0f}"


def join(halves, unit):
    """run lengths of on and off, from a first on"""
    out, last = [], 0
    for v in halves:
        if v == last and out:
            out[-1] += unit
        elif v or out:
            out.append(unit)
        last = v
    return out if last else out[:-1]


def nec(command, address, wide=False):
    data = address if wide else address | (address ^ 0xFF) << 8
    data |= command << 16 | (command ^ 0xFF) << 24
    out = [9000, 4500]
    for i in range(32):
        out += [562.5, 1687.5 if data >> i & 1 else 562.5]
    return out + [562.5]


NEC_REPEAT = [9000, 2250, 562.5]


def rc5(word):
    """13 bits after a start bit"""
    bits = [1] + [word >> i & 1 for i in reversed(range(13))]
    return join([h for b in bits for h in (1 - b, b)], 889)


def rc6(head, data):
    """head is mode and toggle"""
    halves = [1] * 6 + [0] * 2 + [1, 0]
    for i in (3, 2, 1):
        b = head >> i & 1
        halves += [b, 1 - b]
    b = head & 1
    halves += [b, b, 1 - b, 1 - b]
    for i in reversed(range(16)):
        b = data >> i & 1
        halves += [b, 1 - b]
    return join(halves, 444.4)


def sirc(data, n):
    out = [2400]
    for i in range(n):
        out += [600, 1200 if data >> i & 1 else 600]
    return out


async def play(put, times, rate=1.0, stretch=0):
    """output of a demodulator for on and off times, low while on"""
    at = now()
    for i, d in enumerate(times):
        put(i % 2)
        at += d * rate
        await us(at + (0 if i % 2 else stretch) - now())
    put(1)
