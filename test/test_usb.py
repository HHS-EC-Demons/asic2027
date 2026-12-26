# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import usb
from chip import fresh
from usb import ACK, DATA0, DATA1, IN, NAK, OUT, SETUP, STALL

# from usb 2.0 table 9-8 and hid 1.11 appendix b.1 and e
DEVICE = bytes.fromhex("120110010000000809120100000100000001")
CONFIG = bytes.fromhex("09022200010100a032 0904000001030101 00 092111010001223f00 0705810308000a")
KEYS = bytes.fromhex("05010906a101050719e029e71500250175019508810295017508810195057501"
                     "050819012905910295017503910195067508150025650507190029658100c0")


async def plug(dut, error=0.0):
    c = await fresh(dut)
    await c.frame(10, addr=0, words=[0x14, 0])
    h = usb.Host(c, low=True, error=error, pull=lambda: c.uo(0))
    await c.run("usb_kbd")
    cocotb.start_soon(h.run())
    await Timer(5, "us")
    assert h.name(h.state) == "J", "no pull up on d-"
    await h.reset(50)
    await Timer(20, "us")
    return c, h


@cocotb.test()
@cocotb.parametrize(error=[-0.015, 0.0, 0.015])
async def keyboard_enumerates(dut, error):
    c, h = await plug(dut, error)
    assert await h.control(0, 0x80, 6, 0x0100, length=8) == list(DEVICE[:8])
    await h.reset(50)
    await Timer(20, "us")
    assert await h.control(0, 0x00, 5, 9) == []
    await h.strobe()
    assert await h.control(9, 0x80, 6, 0x0100, length=18) == list(DEVICE)
    assert await h.control(9, 0x80, 6, 0x0200, length=9) == list(CONFIG[:9])
    assert await h.control(9, 0x80, 6, 0x0200, length=255) == list(CONFIG)
    await h.strobe()
    assert await h.control(9, 0x80, 8, length=1) == [0]
    assert await h.control(9, 0x00, 9, 1) == []
    assert await h.control(9, 0x80, 8, length=1) == [1]
    assert await h.control(9, 0x80, 0, length=2) == [0, 0]
    assert await h.control(9, 0x21, 10) == []
    assert await h.control(9, 0x81, 6, 0x2200, length=63) == list(KEYS)
    # caps lock light
    assert await h.control(9, 0x21, 9, 0x0200, out=[2]) == []
    assert await c.drain(1, 1) == [2]
    # reports
    assert await h.fetch(9, 1) == (NAK, None)
    want = DATA0
    for report in ([2, 0, 0x0B, 0, 0, 0, 0, 0], [0] * 8, [0xFF] * 8):
        await c.push(0, report)
        await h.strobe()
        assert await h.fetch(9, 1) == (want, report)
        want ^= DATA0 ^ DATA1
        assert await h.fetch(9, 1) == (NAK, None)
    assert h.clash == 0
    assert (await c.status())["late"] == 0


@cocotb.test()
async def keyboard_survives_errors(dut):
    c, h = await plug(dut)
    ask = [0x80, 6, 0, 1, 0, 0, 18, 0]
    # broken packets get no answer
    assert await h.send(SETUP, 0, 0, ask, DATA0, spoil=0x40) is None
    for bad in ([usb.pid(SETUP), 0x00, 0x11], [0xAD, 0x00, 0x10], [usb.pid(SETUP), 0x00],
                usb.token(SETUP, 5, 0), usb.token(IN, 1, 0)):
