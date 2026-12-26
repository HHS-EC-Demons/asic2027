# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer

import usb
from chip import fresh
from usb import ACK, DATA0, DATA1, IN, NAK, OUT, SETUP

BAD = 0x8000


def some(n):
    rng = random.Random(n)
    return [rng.randrange(256) for _ in range(n)]


async def begin(dut, error, jitter, skew=0):
    c = await fresh(dut)
    await c.frame(10, addr=0, words=[0x14, 0])
    d = usb.Cable(c, low=False, error=error)
    d.settle()
    d.jitter = jitter
    d.skew = skew
    await c.run("usb_sniff")
    return c, d


async def play(d, packets, gap=2):
    """gap is bit times from end of a packet to its next one"""
    for body, how in packets:
        await d.say(body, **how)
        await Timer(round((gap - 1) * d.bit), "ps")


async def heard(c, packets):
    """whole packets must match, broken ones only show"""
    for body, how in packets:
        at, n = await c.drain(1, 2, 100)
        if how or body in SPOILT:
            assert n & BAD, usb.now()
            continue
        assert n == len(body)
        first = min(n, 512 - at)
        got = await c.read(at, first) + (await c.read(256, n - first) if n > first else [])
        assert got == body


SOF = usb.token(usb.SOF, 0x25, 0xB)
SPOILT = [usb.data(DATA0, [1, 2, 3])[:-1] + [0], [usb.pid(IN), 1, 2], [0x11], [0xD2, 0x00],
          usb.data(DATA1, some(9))[:-1]]


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(("error", [-0.0025, 0.0025]), (("jitter", "skew"), [(9000, 0), (2000, 14000)]))
async def hears_all_packets(dut, error, jitter, skew):
    c, d = await begin(dut, error, jitter, skew)
    talk = [[SOF], [usb.token(SETUP, 0, 0), usb.data(DATA0, [0x80, 6, 0, 1, 0, 0, 64, 0]), [usb.pid(ACK)]],
            [usb.token(IN, 0x7F, 15), usb.data(DATA1, some(64)), [usb.pid(ACK)]],
            [usb.token(OUT, 1, 2), usb.data(DATA0, []), [usb.pid(NAK)]],
            [usb.token(OUT, 1, 2), usb.data(DATA1, [0xFF] * 20), [usb.pid(usb.STALL)]],
            [usb.token(IN, 3, 1), usb.data(DATA0, [0] * 20), [usb.pid(ACK)]]]
    for part in talk * 2:
        # least gaps inside a transaction
        packets = [(body, {}) for body in part]
        await play(d, packets)
        await heard(c, packets)
    assert await c.pull(1) == [None]
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def flags_broken_packets(dut):
    c, d = await begin(dut, 0.001, 5000)
    good = (usb.data(DATA1, some(12)), {})
    broken = [(b, {}) for b in SPOILT] + [(usb.data(DATA0, some(20)), {"cut": 70}),
                                          (usb.data(DATA0, [0xFF] * 9), {"stuffing": False})]
    for b in broken:
        await play(d, [b, good], gap=8)
        await heard(c, [b, good])
    # one that ends inside its sync says nothing
    await d.say([], cut=3)
    await Timer(7 * d.bit, "ps")
    await play(d, [good])
    await heard(c, [good])
    # bus reset, then silence
    await d.reset(20)
    await play(d, [good, good])
    await heard(c, [good, good])
    assert await c.pull(1) == [None]
