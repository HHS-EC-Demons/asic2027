# SPDX-License-Identifier: Apache-2.0
"""outside uart devices, timed in picoseconds and independent of chip clocks"""

from cocotb.triggers import Timer


async def send(setter, data, baud):
    bit = round(1e12 / baud)
    for b in data:
        setter(0)
        await Timer(bit, "ps")
        for i in range(8):
            setter((b >> i) & 1)
            await Timer(bit, "ps")
        setter(1)
        await Timer(bit, "ps")


async def receive(getter, n, baud, limit_ms=50):
    bit = round(1e12 / baud)
    step = bit // 16
    out = []
    waited = 0
    while len(out) < n:
        while getter():
            await Timer(step, "ps")
            waited += step
            assert waited < limit_ms * 1e9, f"uart gave {len(out)} of {n} bytes"
        await Timer(bit + bit // 2 - step // 2, "ps")
        v = 0
        for i in range(8):
            v |= getter() << i
            await Timer(bit, "ps")
        assert getter() == 1, "no stop bit"
        out.append(v)
        waited = 0
    return out


def parity_bit(v, parity):
    ones = bin(v).count("1") & 1
    return {"even": ones, "odd": ones ^ 1, "mark": 1, "space": 0}[parity]


async def send_any(setter, data, baud, bits=8, parity="none", stop=1, flaw=None):
    """flaw names one broken bit, parity or stop, in every frame"""
    bit = 1e12 / baud
    for v in data:
        frame = [0] + [(v >> i) & 1 for i in range(bits)]
        if parity != "none":
            frame.append(parity_bit(v, parity) ^ (flaw == "parity"))
        frame += [int(flaw != "stop")] * stop
        done = 0
        for i, b in enumerate(frame, 1):
            setter(b)
            await Timer(round(i * bit) - done, "ps")
            done = round(i * bit)
        setter(1)


def decode(line, baud, bits=8, parity="none", stop=1, start=0):
    """frames on a recorded line, with worst edge error and spare time after each in bits"""
    bit = 1e12 / baud
    n = 1 + bits + (parity != "none") + stop
    out = []
    t0 = line.after(start, 0)
    while t0 is not None:
        v = [line.at(t0 + (i + 0.5) * bit) for i in range(n)]
        data = sum(b << i for i, b in enumerate(v[1:1 + bits]))
        good = parity == "none" or v[1 + bits] == parity_bit(data, parity)
        off = [(t - t0) / bit for t in line.between(t0, t0 + (n - 0.5) * bit)]
        end = line.after(t0 + (n - 0.5) * bit, 0)
        out.append({"data": data, "parity": good, "stop": all(v[n - stop:]), "at": t0,
                    "error": max((abs(x - round(x)) for x in off), default=0),
                    "spare": None if end is None else (end - t0) / bit - n})
        t0 = end
    return out


async def feed(chip, q, words):
    """push more words than a queue holds, each once there is room"""
    for w in words:
        while not (await chip.frame(8, read=4))[3] >> (8 + q) & 1:
            pass
        await chip.push(q, [w])
