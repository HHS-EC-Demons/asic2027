# SPDX-License-Identifier: Apache-2.0

import cocotb

import joybus
from chip import fresh
from pulse import Line, collect, us

N64 = {(0x00,): [0x05, 0x00, 0x02], (0x01,): [0x80, 0x01, 0x7F, 0x80]}
CUBE = {(0x00,): [0x09, 0x00, 0x03], (0x40, 0x03, 0x02): [0x10, 0x80, 1, 2, 3, 4, 0xFE, 0xFF]}


@cocotb.test()
@cocotb.parametrize((("answers", "unit", "delay"), [(N64, 0.94, 2), (CUBE, 1.06, 50)]))
async def console(dut, answers, unit, delay):
    c = await fresh(dut)
    line = Line(c, rise=0.1)
    pad = joybus.Pad(line, answers, unit, delay)
    cocotb.start_soon(pad.run())
    await c.run("joybus_ctrl")
    for cmd, reply in answers.items():
        await c.push(0, [len(cmd) << 8 | len(reply), *cmd])
        assert await collect(c, 1, len(reply) + 1) == reply + [0x100]
    # a pad that stops early, one that is silent, then a good poll
    cmd, reply = list(answers.items())[-1]
    await c.push(0, [len(cmd) << 8 | 9, *cmd])
    assert await collect(c, 1, len(reply) + 1) == reply + [0x200]
    await c.push(0, [0x0103, 0x55])
    assert await collect(c, 1, 1) == [0x200]
    await c.push(0, [len(cmd) << 8 | len(reply), *cmd])
    assert await collect(c, 1, len(reply) + 1) == reply + [0x100]
    assert pad.heard == [list(k) for k in answers] + [list(cmd), [0x55], list(cmd)]
    assert (await c.status())["late"] == 0


@cocotb.test()
@cocotb.parametrize((("kind", "unit"), [("n64", 0.94), ("n64", 1.06), ("cube", 1.0)]))
async def pad(dut, kind, unit):
    c = await fresh(dut)
    line = Line(c, rise=0.1)
    await c.run("joybus_pad")
    answers = N64
    if kind == "cube":
        answers = CUBE
        await c.write(0, [0x00, 0, 16, 3, 0x40, 2, 24, 8, 0x100])
        await c.write(16, answers[(0x00,)])
    poll = list(answers)[-1]
    await c.write(24, answers[poll])
    await us(20)
    for cmd in (*answers, poll, poll):
        await joybus.send(line, cmd, 1, unit)
        data, stop = await joybus.hear(line, 60)
        assert data == answers[cmd] and 1.6 <= stop <= 2.4
        await us(20)
    # a command cut short and one nobody knows both get silence
    await joybus.send(line, [], 1)
    await us(3)
    await joybus.send(line, [], 1)
    assert await joybus.hear(line, 100) is None
    await joybus.send(line, [0x33], 1)
    assert await joybus.hear(line, 100) is None
    await joybus.send(line, poll, 1, unit)
    assert (await joybus.hear(line, 60))[0] == answers[poll]
    assert (await c.status())["late"] == 0
