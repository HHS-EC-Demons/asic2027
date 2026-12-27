# SPDX-License-Identifier: Apache-2.0
"""sdq as phones use it with accessories, one open drain wire, times in us as people measured them"""

import random

import cocotb

from chip import fresh
from onewire import crc8
from pulse import Line, collect, us

# low for a 1, a 0 and a break, all at one end of what is allowed, then in between
FAST, SLOW, USUAL = (1.0, 6.0, 12.5), (2.3, 7.8, 15.8), (1.7, 7.0, 14.0)
REST = (3, 8.5), (16, 21)       # high after a 0 and a 1, then same at end of a byte
r = random.Random(6)
# requests with answers of an accessory, a checksum comes behind each
TALKS = [([0x74, 0x00, 0x02], [0x75, 0x10, 0x0C, 0, 0, 0, 0], USUAL),
         ([0x70], [0x71, 0xFF, 0xFF, 0xFF], FAST),
         ([0xFF] * 5, [r.randrange(256) for _ in range(12)], SLOW),
         ([0x00] + [r.randrange(256) for _ in range(6)], [0x00], USUAL)]
IDS = [[0x10, 0x0C, 0, 0, 0, 0], [0xFF] * 6, [r.randrange(256) for _ in range(6)]]


def crc(data):
    """x8 + x5 + x4 + 1 as in 1-wire, but it starts from all ones, which acts on a first byte"""
    return crc8([data[0] ^ 0xFF] + data[1:])


async def low(line, t, rest):
    line.pull("far")
    await us(t)
    line.pull("far", False)
    await us(rest)


async def send(line, data, times, bits=None):
    """low bit first, and a longer rest after each byte"""
    todo = [(b >> i & 1, i) for b in data for i in range(8)]
    for b, i in todo[:bits]:
        await low(line, times[1 - b], REST[i == 7][b])


async def hear(line, limit):
    """bytes, or -1 for a break, until a break after some bytes or silence, checking times"""
    out, bits = [], []
    t = await line.wait(0, limit)
    while t:
        up = await line.wait(1)
        w = up - t - line.rise
        if 12 <= w <= 16:
            out.append(-1)
            assert not bits, "break inside a byte"
            if len(out) > 1:
                return out
            least = 2.5
        else:
            assert 1 <= w <= 2.5 or 6 <= w <= 8, f"low for {w:.2f} us"
            bits.append(int(w < 4))
            least = REST[len(bits) == 8][bits[-1]]
            if len(bits) == 8:
                out.append(sum(b << i for i, b in enumerate(bits)))
                bits = []
        t = await line.wait(0, 40)
        assert t is None or t - up >= least, f"rest of {t - up:.2f} us"
    assert not bits, "silence inside a byte"
    return out


async def begin(dut, name):
    c = await fresh(dut)
    await c.frame(0xA, addr=2, words=[0x8C, 0])
    line = Line(c)
    await c.run(name)
    return c, line


@cocotb.test()
async def host(dut):
    c, line = await begin(dut, "sdq_host")
    assert crc([0x74, 0x00, 0x02]) == 0x1F                  # seen on a real wire

    async def ask(request, answer, times, want, wait=4, **k):
        heard = cocotb.start_soon(hear(line, 100))
        await c.push(0, [len(request), *request])
        assert await heard == [-1, *request, crc(request), -1]
        await us(wait)
        await send(line, answer, times, **k)
        assert await collect(c, 1, len(want)) == want
        assert await c.pull(1) == [None]

    for request, answer, times in TALKS:
        answer = answer + [crc(answer)]
        await ask(request, answer, times, answer + [0x100])
    good = [0x75, 0x5A, crc([0x75, 0x5A])]
    await ask([0x74], [0x75, 0x5B, good[2]], USUAL, [0x75, 0x5B, good[2], 0x200])
    await ask([0x74], good, USUAL, good[:2] + [0x200], bits=20)     # stops inside a byte
    await ask([0x74], [], USUAL, [0x300])
    await ask([0x74], good, USUAL, good + [0x100], wait=2000)
    assert (await c.status())["late"] == 0


@cocotb.test()
async def accessory(dut):
    c, line = await begin(dut, "sdq_device")

    async def say(data, times, **k):
        await low(line, times[2], 4.5)
        await send(line, data, times, **k)
        await low(line, times[2], 1)

    for number, times in zip(IDS, (USUAL, FAST, SLOW)):
        await c.write(0, number)
        answer = [0x75] + number
        await say([0x74, 0x00, 0x02, 0x1F], times)
        assert await hear(line, 2200) == answer + [crc(answer)]
        await us(30)
    await say([0x74, 0x00, 0x02, 0x1E], USUAL)              # wrong checksum
    assert await hear(line, 300) == []
    await say([0x74, 0x00, 0x02, 0x1F], USUAL, bits=29)     # short
    assert await hear(line, 300) == []
    await say([0x72, 0x55, crc([0x72, 0x55])], USUAL)       # not for us
    assert await hear(line, 300) == []
    assert await collect(c, 1, 1) == [0x72]
    await low(line, 24, 1100)                               # wakes an accessory
    await say([0x74, 0x00, 0x02, 0x1F], USUAL)
    assert await hear(line, 2200) == answer + [crc(answer)]
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0
