# SPDX-License-Identifier: Apache-2.0

import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import mil1553
from chip import fresh, program
from mil1553 import HALF, Bus, halves

OUT, IN = 0, 32
# jitter of 75 ns moves two crossings up to 150 ns apart, all a receiver has to bear
SPAN = 20e6                     # ps nobody may answer in, more than any response time


def some(n, seed):
    rng = random.Random(seed)
    return [rng.randrange(65536) for _ in range(n)]


def command(station, send, sub, count):
    return station << 11 | send << 10 | sub << 5 | count % 32


def message(first, data=()):
    out = halves("c", first)
    for w in data:
        out += halves("d", w)
    return out


async def begin(dut, entry):
    c = await fresh(dut)
    c.set_ui(0, 0)
    c.set_ui(1, 0)
    prog = program("mil1553")
    await c.load(prog)
    await c.go(prog.labels[entry])
    await Timer(5, "us")
    return c, Bus(c)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(rate=[-1e-3, 1e-3], jitter=[0, 75_000])
async def terminal(dut, rate, jitter):
    c, bus = await begin(dut, "terminal")
    stored = some(32, 9)
    await c.write(OUT, stored)

    async def ask(levels, want):
        end = await bus.say(levels, rate, jitter)
        await Timer(round(SPAN), "ps")
        got = await bus.quiet(4e6)
        assert [g[2] for g in got] == ([want] if want else [])
        if want:
            # from middle of a last bit to middle of a sync
            assert 4e6 <= got[0][0] + 3 * HALF - end <= 12e6

    ok, error, call = 5 << 11, 5 << 11 | 0x400, 5 << 11 | 0x10
    served = []
    for n in (1, 5, 32):
        data = some(n, n)
        order = command(5, 0, 3, n)
        await ask(message(order, data), [("c", ok)])
        assert await c.read(IN, n) == data
        order2 = command(5, 1, 30, n)
        await ask(message(order2), [("c", ok)] + [("d", w) for w in stored[:n]])
        served += [order, order2]
    # traffic of others, a status looks like a command
    await ask(message(command(6, 0, 3, 2), [1, 2]), None)
    await ask(message(4 << 11, [command(5, 1, 1, 1)]), None)
    # mode codes, 2 asks for a status and 17 brings one word
    status, sync = command(5, 1, 0, 2), command(5, 0, 31, 17)
    await ask(message(status), [("c", ok)])
    await ask(message(sync, [0xBEEF]), [("c", ok)])
    assert await c.read(IN) == [0xBEEF]
    # all stations hear, nobody answers
    everyone = command(31, 0, 1, 2)
    await ask(message(everyone, [0x1234, 0x5678]), None)
    assert await c.read(IN, 2) == [0x1234, 0x5678]
    await ask(message(status), [("c", call)])
    served += [status, sync, everyone, status]
    assert await c.drain(1, len(served), 200) == served
    # each fault stays silent and shows in a next status
    two = command(5, 0, 1, 2)
    faults = [message(two, [7]) + halves("d", 8, spoil=True), message(two, [7]), message(two, [7, 8, 9]),
              message(two, [7]) + halves("c", 8), message(two, [7, 8])[:-5]]
    for levels in faults:
        await ask(levels, None)
        await ask(message(status), [("c", error)])
        await ask(message(status), [("c", error)])
        await ask(message(two, [3, 4]), [("c", ok)])
        assert await c.drain(1, 3, 100) == [status, status, two]
    # a command with bad parity is none at all
    await ask(halves("c", two, spoil=True), None)
    await ask(message(status), [("c", ok)])
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def terminal_keeps_up(dut):
    """messages with least gap, 4 us from last bit to next sync"""
    c, bus = await begin(dut, "terminal")
    end = await bus.say(message(command(9, 0, 1, 1), [0]))
    for i in range(4):
        await Timer(round(end + 4e6 - 3 * HALF - get_sim_time("ps")), "ps")
        end = await bus.say(message(command(5, 0, 1, 1), [0x100 + i]))
        await Timer(12, "us")
        got = await bus.quiet(1e6)
        assert [g[2] for g in got] == [[("c", 5 << 11)]]
        word = cocotb.start_soon(c.read(IN))
        wait = got[0][1] - HALF + 4e6 - 3 * HALF - get_sim_time("ps")
        await Timer(max(1, round(wait)), "ps")
        end = await bus.say(message(command(9, 0, 1, 1), [i]))
        assert await word == [0x100 + i]
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(rate=[-1e-3, 1e-3], jitter=[0, 75_000], delay=[4e6, 12e6])
async def control(dut, rate, jitter, delay):
    c, bus = await begin(dut, "control")
    stored = some(32, 5)
    await c.write(OUT, stored)

    async def order(word, sent, answer):
        """chip sends a command, an outside terminal answers after delay"""
        await c.push(0, [word])
        await Timer(20, "us")
        start, end, words = (await bus.quiet(1e6))[0]
        assert words == [("c", word)] + [("d", w) for w in sent]
        if answer:
            await Timer(round(end - HALF + delay - 3 * HALF - get_sim_time("ps")), "ps")
            await bus.say(answer, rate, jitter)

    ok = 7 << 11
    for n in (1, 6, 32):
        await order(command(7, 0, 2, n), stored[:n], message(ok))
        assert await c.drain(2, 2, 100) == [0, ok]
        data = some(n, n)
        await order(command(7, 1, 2, n), [], message(ok, data))
        assert await c.drain(2, 2, 100) == [0, ok]
        assert await c.read(IN, n) == data
    await order(command(7, 1, 0, 2), [], message(ok))
    assert await c.drain(2, 2, 100) == [0, ok]
    await order(command(31, 0, 2, 2), stored[:2], None)
    assert await c.drain(2, 2, 100) == [0, 0]
    # a terminal that heard an error sends its status alone
    await order(command(7, 1, 2, 3), [], message(ok | 0x400))
    assert await c.drain(2, 2, 100) == [0, ok | 0x400]
    bad = [None, message(6 << 11), halves("c", ok, spoil=True), message(ok, [1]),
           message(ok, [1]) + halves("d", 2, spoil=True)]
    for answer in bad:
        await order(command(7, 1, 2, 2), [], answer)
        assert await c.drain(2, 1, 100) == [1]
    await order(command(7, 0, 2, 1), stored[:1], message(ok))
    assert await c.drain(2, 2, 100) == [0, ok]
    assert (await c.status())["late"] == 0
