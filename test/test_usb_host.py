# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import usb
from chip import fresh

MOUSE = bytes.fromhex("120100020000000878563412000101020001")
CONFIG = bytes.fromhex("09022200010100a0310904000001030102000921110100012232000705810304000a")
REPORTS = [[0, 5, 0xFB, 0], [1, 0, 0, 0], [0, 0, 0, 0xFF]]
ASKED = ["8006000100000800", "0005050000000000", "8006000100001200", "800600020000ff00",
         "0009010000000000", "210b000000000000", "210a000000000000"]
STEP, REPORT, GONE = 0x100, 0x200, 0x300


async def begin(dut, error, reports, **defs):
    c = await fresh(dut)
    await c.frame(10, addr=0, words=[0x14, 0])
    d = usb.Device(c, MOUSE, CONFIG, reports, error)
    d.skew = 210000 if error else 0
    cocotb.start_soon(d.run())
    live = cocotb.start_soon(d.live())
    await c.run("usb_host", **defs)
    return c, d, live


async def reads(c, d, what):
    got = []
    end = usb.now() + 40e9
    while len(got) < len(what):
        v = (await c.pull(1))[0]
        if v is None:
            assert usb.now() < end, f"{got}, requests {d.requests}, {len(d.strobes)} keep alives"
            await Timer(50, "us")
        else:
            got.append(v)
    assert got == what, d.requests


def setup_steps():
    out = []
    for part in (MOUSE[:8], [], MOUSE, CONFIG, [], [], []):
        out += list(part) + [STEP]
    return out


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def sets_up_a_mouse_in_real_time(dut):
    c, d, live = await begin(dut, 0.0, REPORTS[:1], REST=2, EVERY=2)
    await Timer(100, "us")
    d.plug(True)
    await reads(c, d, setup_steps() + REPORTS[0] + [REPORT])
    assert d.requests == ASKED
    assert len(d.resets) == 1 and d.resets[0] >= 10e9
    for a, b in zip(d.strobes, d.strobes[1:]):
        assert abs(b - a - 1e9) < 5e5, f"{b - a} ps between keep alives"
    assert d.clash == 0 and not live.done()
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=80, timeout_unit="ms")
@cocotb.parametrize(error=[-0.015, 0.015])
async def survives_a_bad_mouse(dut, error):
    c, d, live = await begin(dut, error, REPORTS, ATTACH=3000, RESET=1, REST=1, EVERY=1)
    # each answer in turn is lost, refused or spoilt
    d.trouble = ["drop", None, "nak", "nak", "deaf", None, "bad", None, None, "drop", "bad", None]
    d.plug(True)
    await reads(c, d, setup_steps())
    d.trouble = [None, "bad", "deaf", None, "drop", "nak"]
    for r in REPORTS:
        await reads(c, d, r + [REPORT])
    # unplugged and back again
    d.plug(False)
    await reads(c, d, [GONE])
    d.clear()
    d.requests, d.reports = [], [REPORTS[1]]
    await Timer(200, "us")
    d.plug(True)
    await reads(c, d, setup_steps() + REPORTS[1] + [REPORT])
    assert d.requests == ASKED
    # a stall starts all over
    d.trouble = ["stall"]
    await reads(c, d, [GONE])
    assert d.clash == 0 and not live.done()
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def goes_on_if_a_mouse_refuses_its_last_steps(dut):
    """a mouse needs no idle time, so many stall this request, and only keyboards and mice with a boot protocol take one before"""
    c, d, live = await begin(dut, 0.0, REPORTS, ATTACH=3000, RESET=1, REST=1, EVERY=1)
    d.refuse = [[0x21, 0x0B], [0x21, 0x0A]]
    d.plug(True)
    await reads(c, d, setup_steps() + [v for r in REPORTS for v in [*r, REPORT]])
    assert d.requests == ASKED
    # any other step has to work
    d.plug(False)
    await reads(c, d, [GONE])
    d.clear()
    d.refuse = [[0, 9]]
    await Timer(200, "us")
    d.plug(True)
    await reads(c, d, setup_steps()[:-3] + [GONE])
    assert d.clash == 0 and not live.done()
    assert (await c.status())["late"] == 0
