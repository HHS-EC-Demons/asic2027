# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import usb
from chip import fresh
from test_usb import CONFIG, DEVICE, KEYS
from usb import ACK, DATA0, DATA1, IN, NAK, OUT, SETUP, STALL

SOF = usb.token(usb.SOF, 0x55, 3)


async def plug(dut, error=0.0, jitter=0, skew=0):
    c = await fresh(dut)
    await c.frame(10, addr=0, words=[0x14, 0])
    h = usb.Host(c, low=False, error=error, pull=lambda: c.uo(0))
    h.jitter = jitter
    h.skew = skew
    await c.run("usb_fs_kbd")
    cocotb.start_soon(h.run())
    await Timer(5, "us")
    assert h.name(h.state) == "J", "no pull up on d+"
    await h.reset(20)
    await Timer(5, "us")
    return c, h


async def patient(h, *args, **kw):
    """sends or fetches again while a device is busy"""
    for _ in range(20):
        r = await (h.send if len(args) > 3 else h.fetch)(*args, **kw)
        if r not in (NAK, (NAK, None)):
            return r
    raise AssertionError("busy for ever")


async def control(h, addr, s, out=None):
    """control transfer, retries while busy, returns bytes read, or stall"""
    assert await h.send(SETUP, addr, 0, s, DATA0) == ACK
    want, got, length = DATA1, [], s[6] | s[7] << 8
    if out:
        r = await patient(h, OUT, addr, 0, out, want)
        if r == STALL:
            return "stall"
        assert r == ACK
    elif length:
        while True:
            p, part = await patient(h, addr, 0)
            if p == STALL:
                return "stall"
            assert p == want
            got += part
            want ^= DATA0 ^ DATA1
            if len(part) < 8 or len(got) >= length:
                break
        assert await patient(h, OUT, addr, 0, [], DATA1) == ACK
        return got
    p, part = await patient(h, addr, 0)
    if p == STALL:
        return "stall"
    assert (p, part) == (DATA1, [])
    return got


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(("error", [-0.0025, 0.0025]), (("jitter", "skew"), [(9000, 0), (2000, 14000)]))
async def keyboard_enumerates(dut, error, jitter, skew):
    c, h = await plug(dut, error, jitter, skew)
    assert await control(h, 0, [0x80, 6, 0, 1, 0, 0, 8, 0]) == list(DEVICE[:8])
    await h.reset(20)
    await Timer(5, "us")
    assert await control(h, 0, [0, 5, 9, 0, 0, 0, 0, 0]) == []
    await h.wait_gap()
    await h.say(SOF)
    assert await control(h, 9, [0x80, 6, 0, 1, 0, 0, 18, 0]) == list(DEVICE)
    assert await control(h, 9, [0x80, 6, 0, 2, 0, 0, 255, 0]) == list(CONFIG)
    assert await control(h, 9, [0x00, 9, 1, 0, 0, 0, 0, 0]) == []
    assert await control(h, 9, [0x80, 8, 0, 0, 0, 0, 1, 0]) == [1]
    assert await control(h, 9, [0x81, 6, 0, 0x22, 0, 0, 63, 0]) == list(KEYS)
    assert await control(h, 9, [0x21, 9, 0, 2, 0, 0, 1, 0], out=[2]) == []
    assert await c.drain(1, 1) == [2]
    assert await h.fetch(9, 1) == (NAK, None)
    want = DATA0
    for report in ([2, 0, 0x0B, 0, 0, 0, 0, 0], [0] * 8, [0xFF] * 8):
        await c.push(0, report)
        await Timer(5, "us")
        assert await h.fetch(9, 1) == (want, report)
        want ^= DATA0 ^ DATA1
        await Timer(5, "us")
        assert await h.fetch(9, 1) == (NAK, None)
    assert h.clash == 0
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def keyboard_survives_errors(dut):
    c, h = await plug(dut)
    ask = [0x80, 6, 0, 1, 0, 0, 18, 0]
    assert await h.send(SETUP, 0, 0, ask, DATA0, spoil=0x40) is None
    for bad in ([usb.pid(SETUP), 0x00, 0x11], [0xAD, 0x00, 0x10], [usb.pid(SETUP), 0x00],
                usb.token(SETUP, 5, 0), usb.token(IN, 1, 0), usb.token(IN, 0, 2), SOF):
        await h.wait_gap()
        await h.say(bad)
        assert await h.answer() is None
    # data nobody asked for, or meant for another device
    await h.say(usb.data(DATA0, ask))
    assert await h.answer() is None
    assert await h.send(SETUP, 3, 0, ask, DATA0) is None
    # cut off inside a byte, then a stuffing error
    await h.say(usb.data(DATA0, ask), cut=37)
    assert await h.answer() is None
    await h.say([usb.pid(DATA0), 0xFF, 0xFF, 0xFF, 0], stuffing=False)
    assert await h.answer() is None
    # requests it does not know
    assert await control(h, 0, [0x80, 6, 0, 3, 0, 0, 4, 0]) == "stall"
    assert await control(h, 0, [0x40, 0x77, 0, 0, 0, 0, 1, 0], out=[1]) == "stall"
    # a lost ack repeats same data with same pid
    assert await h.send(SETUP, 0, 0, ask, DATA0) == ACK
    await Timer(5, "us")
    first = await h.fetch(0, 0, ack=False)
    assert first == (DATA1, list(DEVICE[:8]))
    assert await h.fetch(0, 0) == first
    assert await h.fetch(0, 0) == (DATA0, list(DEVICE[8:16]))
    assert await h.fetch(0, 0) == (DATA1, list(DEVICE[16:]))
    assert await h.send(OUT, 0, 0, [], DATA1) == ACK
    # repeated data is acked again and kept once
    assert await h.send(SETUP, 0, 0, [0x21, 9, 0, 2, 0, 0, 1, 0], DATA0) == ACK
    await Timer(5, "us")
    assert await h.send(OUT, 0, 0, [5], DATA1) == ACK
    assert await h.send(OUT, 0, 0, [5], DATA1) == ACK
    assert await h.fetch(0, 0) == (DATA1, [])
    assert await c.drain(1, 1) == [5] and await c.pull(1) == [None]
    # a reset clears its address
    assert await control(h, 0, [0, 5, 77, 0, 0, 0, 0, 0]) == []
    assert await control(h, 77, [0x80, 8, 0, 0, 0, 0, 1, 0]) == [0]
    await h.reset(20)
    await Timer(5, "us")
    assert await control(h, 0, ask) == list(DEVICE)
    assert h.clash == 0
    assert (await c.status())["late"] == 0
