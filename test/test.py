# SPDX-License-Identifier: Apache-2.0

import cocotb

import uart
from chip import fresh


@cocotb.test()
async def host_memory(dut):
    c = await fresh(dut)
    words = [0x1234, 0xFFFF, 0x0000, 0xA55A, 0x8001]
    await c.write(0x20, words)
    assert await c.read(0x20, 5) == words
    s = await c.status()
    assert s["alive"] == 0 and s["version"] == 0x2027
    assert await c.pull(3) == [None]
    await c.push(3, [7, 8, 9])
    assert await c.pull(3, 4) == [7, 8, 9, None]


@cocotb.test()
async def uart_transmit(dut):
    c = await fresh(dut)
    await c.run("uart_tx")
    data = [0x00, 0xFF, 0x55, 0x41, 0x80, 0x01]
    task = cocotb.start_soon(uart.receive(lambda: c.uo(0), len(data), 115200))
    await c.push(0, data)
    assert await task == data


@cocotb.test()
async def uart_receive(dut):
    c = await fresh(dut)
    await c.run("uart_rx")
    data = [0x00, 0xFF, 0x55, 0x41, 0x80, 0x01]
    await uart.send(lambda v: c.set_ui(0, v), data, 115200)
    assert await c.drain(1, len(data)) == data


@cocotb.test()
async def uart_unknown_rate(dut):
    c = await fresh(dut)
    await c.run("uart_guess")
    data = list(b"hello chip")
    for baud, half in ((115200, 260), (921600, 32)):
        assert (await c.status())["alive"] == 0xFF
        await uart.send(lambda v: c.set_ui(0, v), data, baud)
        got = await c.drain(1, len(data) + 1)
        assert got == [half] + data
        s = await c.status()
        assert bin(s["alive"]).count("1") == 2 and s["late"] == 0
        await c.stop()
        await c.go(0)
