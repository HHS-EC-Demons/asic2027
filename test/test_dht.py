# SPDX-License-Identifier: Apache-2.0

import cocotb

import dht
from chip import fresh
from pulse import Line, collect, us


@cocotb.test()
async def reader(dut):
    c = await fresh(dut)
    line = Line(c)
    await c.run("dht22_read")

    async def ask(data, times, n, bits=40):
        if data:
            cocotb.start_soon(dht.sensor(line, data, times, bits))
        await c.push(0, [1])
        got = await collect(c, 1, n)
        await us(1000)
        assert await c.pull(1) == [None]
        return got

    warm, cold = dht.frame(652, 351), dht.frame(1000, 0x8065)   # cold is minus 10.1
    assert await ask(warm, dht.SHORT, 3) == [0, 652, 351]
    assert await ask(cold, dht.LONG, 3) == [0, 1000, 0x8065]
    assert await ask(warm[:4] + [warm[4] ^ 4], dht.LONG, 1) == [2]
    assert await ask(warm, dht.LONG, 1, bits=17) == [1]
    assert await ask(None, None, 1) == [1]
    assert await ask(warm, dht.LONG, 3) == [0, 652, 351]
    assert (await c.status())["late"] == 0


@cocotb.test()
async def sensor(dut):
    c = await fresh(dut)
    line = Line(c)
    await c.run("dht22_sensor")
    for humidity, temperature, start in ((652, 351, 800), (0xFF, 0x8065, 3000)):
        await c.write(0, [humidity, temperature])
        # a low too short to be a start pulse gets no answer
        line.pull("noise")
        await us(300)
        line.pull("noise", False)
        await us(400)
        assert line.level
        assert await dht.read(line, start) == dht.frame(humidity, temperature)
        await us(200)
    assert (await c.status())["late"] == 0
