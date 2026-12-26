# SPDX-License-Identifier: Apache-2.0
"""outside dht22 sensor and reader, times in us from its data sheet"""

from pulse import now, us

# release to answer, answer low, answer high, low before a bit, high of a 0, high of a 1, end low
SHORT = (20, 75, 75, 48, 22, 68, 45)
LONG = (200, 85, 85, 55, 30, 75, 55)


def frame(humidity, temperature):
    data = [humidity >> 8, humidity & 255, temperature >> 8, temperature & 255]
    return data + [sum(data) & 255]


async def sensor(line, data, times, bits=40):
    """answer one start pulse"""
    go, low, high, gap, zero, one, end = times
    start = await line.wait(0)
    up = await line.wait(1)
    assert 800 <= up - start <= 20000, f"start pulse of {up - start} us"
    await us(go)
    line.pull("dht")
    await us(low)
    line.pull("dht", False)
    await us(high)
    for i in range(bits):
        line.pull("dht")
        await us(gap)
        line.pull("dht", False)
        await us(one if data[i // 8] >> (7 - i % 8) & 1 else zero)
    line.pull("dht")
    await us(end)
    line.pull("dht", False)


async def read(line, start=1000):
    """ask for a reading, check every time in it, return five bytes"""
    line.pull("reader")
    await us(start)
    line.pull("reader", False)
    last = await line.wait(1)
    times = []
    for i in range(3 + 80 + 1):
        t = await line.wait(i % 2, 300)
        assert t, f"sensor stopped after {i} edges"
        times.append(t - last)
        last = t
    limits = list(zip(SHORT, LONG))
    for i, w in enumerate(times):
        k = i if i < 3 else 6 if i == 83 else 3 if i % 2 else 4 if w < 50 else 5
        a, b = limits[k]
        # a pull up adds a little to each low and takes it from each high
        assert a - 0.3 <= w <= b + 0.3, f"time {i} is {w:.1f} us, allowed {a} to {b}"
    bits = "".join("1" if w > 50 else "0" for w in times[4:83:2])
    return [int(bits[i:i + 8], 2) for i in range(0, 40, 8)]
