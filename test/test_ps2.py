# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import ps2
from board import Board
from chip import fresh


@cocotb.test()
async def ps2_host(dut):
    c = await fresh(dut)
    b = Board(c)
    kbd = ps2.Device(b, 30)
    cocotb.start_soon(b.run())
    await c.run("ps2_host", LIMIT=12000)
    cocotb.start_soon(kbd.listen())
    for byte in (0x1C, 0xF0):
        assert await kbd.send(byte)
    assert await c.drain(1, 2) == [0x1C, 0xF0]
    await kbd.send(0xFF, spoil=1)
    assert await c.drain(1, 1) == [0x1FF]
    # a frame that stops half way is dropped, next one still arrives
    await kbd.send(0x12, bits=5)
    await Timer(250, "us")
    assert await c.drain(1, 1) == [0x200]
    await kbd.send(0x5A)
    assert await c.drain(1, 1) == [0x5A]
    # host to device
    for byte in (0xED, 0x02):
        await c.push(0, [byte])
        assert await c.drain(1, 1, 3000) == [0x400]
    assert kbd.got == [0xED, 0x02]
    assert not b.clashes


@cocotb.test()
async def ps2_host_slow(dut):
    """a device at 10 kHz, slowest there is"""
    c = await fresh(dut)
    b = Board(c)
    kbd = ps2.Device(b, 50)
    cocotb.start_soon(b.run())
    await c.run("ps2_host", LIMIT=12000)
    cocotb.start_soon(kbd.listen())
    assert await kbd.send(0xAA)
    assert await c.drain(1, 1) == [0xAA]
    await c.push(0, [0xF3])
    assert await c.drain(1, 1, 3000) == [0x400]
    assert kbd.got == [0xF3]
    assert not b.clashes


@cocotb.test()
async def ps2_host_cuts_in(dut):
    """a host byte stops a frame on its way, which then comes again"""
    c = await fresh(dut)
    b = Board(c)
    kbd = ps2.Device(b, 30)
    cocotb.start_soon(b.run())
    await c.run("ps2_host", LIMIT=12000)
    cocotb.start_soon(kbd.listen())
    task = cocotb.start_soon(kbd.send(0x77))
    await Timer(300, "us")
    await c.push(0, [0xF4])
    assert await task is False
    assert await c.drain(1, 1, 3000) == [0x400]
    assert kbd.got == [0xF4]
    assert await kbd.send(0x77)
    assert await c.drain(1, 1) == [0x77]
    # nobody answers
    kbd.answer = False
    await c.push(0, [0xFE])
    assert await c.drain(1, 1, 3000) == [0x800]
    await Timer(10, "us")
    assert b.level[ps2.CLK] == b.level[ps2.DATA] == 1


@cocotb.test()
async def ps2_device(dut):
    c = await fresh(dut)
    b = Board(c)
    h = ps2.Host(b)
    cocotb.start_soon(b.run())
    await c.run("ps2_device")
    await c.push(0, [0x1C, 0xE0])
    assert [await h.receive(), await h.receive()] == [0x1C, 0xE0]
    await Timer(60, "us")
    assert await h.send(0xED)
    assert await c.drain(1, 1) == [0xED]
    await Timer(60, "us")
    assert await h.send(0x01, spoil=1)
    assert await c.drain(1, 1) == [0x101]
    # held off in a frame, a device sends that byte again
    await c.push(0, [0xAA])
    for _ in range(4):
        await b.fall(ps2.CLK)
    await b.rise(ps2.CLK)
    await Timer(5, "us")
    await h.stop()
    assert await h.receive() == 0xAA
    assert not b.clashes and (await c.status())["late"] == 0


@cocotb.test()
async def ps2_device_late_host(dut):
    """some hosts move data soon after a rise of clock, one on opencores.org 4 us after"""
    c = await fresh(dut)
    b = Board(c)
    h = ps2.Host(b)
    cocotb.start_soon(b.run())
    await c.run("ps2_device")
    for byte, late in ((0x22, 4.4), (0xED, 4.4), (0xA5, 0.2), (0x5B, 20)):
        assert await h.send(byte, late=late)
        assert await c.drain(1, 1) == [byte]
        await Timer(60, "us")
    assert not b.clashes and (await c.status())["late"] == 0
