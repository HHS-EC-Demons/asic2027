# SPDX-License-Identifier: Apache-2.0
"""outside cec initiator and follower, times in ms from hdmi 1.3 supplement 1"""

from pulse import now, us

# low and whole length of a start bit, then low of a 1, low of a 0 and whole length of a bit
TYPICAL = (3.7, 4.5, 0.6, 1.5, 2.4)
SHORT = (3.5, 4.3, 0.4, 1.3, 2.05)
LONG = (3.9, 4.7, 0.8, 1.7, 2.75)


async def ms(t):
    await us(t * 1000)


async def pulse(line, low, whole, sample=1.05):
    """one bit, returns level at sample time"""
    start = now()
    line.pull("far")
    await ms(low)
    line.pull("far", False)
    await us(start + sample * 1000 - now())
    v = line.level
    if whole:
        await us(start + whole * 1000 - now())
    return v


async def send(line, data, times, stop_after=None):
    """returns one ack level for each byte"""
    start_low, start_all, one, zero, whole = times
    acks = []
    await pulse(line, start_low, start_all)
    for i, b in enumerate(data):
        bits = [b >> k & 1 for k in reversed(range(8))] + [int(i == len(data) - 1)]
        for v in bits[:stop_after]:
            await pulse(line, one if v else zero, whole)
        if stop_after:
            return None
        acks.append(await pulse(line, one, whole))
    return acks


async def follow(line, mine):
    """one frame, acked if header names one of mine, checking every time on its way"""
    t = await line.wait(0)
    up = await line.wait(1)
    fall = await line.wait(0)
    assert 3500 <= up - t <= 3900 and 4300 <= fall - t <= 4700, "start bit is off"
    data, ack = [], False
    while True:
        v = 0
        for _ in range(9):
            up = await line.wait(1)
            low = up - fall
            assert 400 <= low <= 800 or 1300 <= low <= 1700, f"low for {low} us"
            v = v << 1 | (low < 1050)
            last, fall = fall, await line.wait(0)
            assert 2050 <= fall - last <= 2750, f"bit of {fall - last} us"
        data.append(v >> 1)
        ack = data[0] & 15 in mine
        if ack:
            line.pull("near")
            await ms(1.5)
            line.pull("near", False)
        up = await line.wait(1)
        assert ack or 400 <= up - fall <= 800, "ack slot is off"
        if v & 1:
            return data
        last, fall = fall, await line.wait(0)
        assert 2050 <= fall - last <= 2750, f"bit of {fall - last} us"
