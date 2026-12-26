# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.triggers import Timer

import can
from can import Frame
from chip import fresh

KBIT = {1000: 60, 500: 120, 250: 240, 125: 480}
STD = [Frame(0x123, [0xDE, 0xAD, 0xBE, 0xEF, 0x00, 0xFF, 0x55, 0x01]), Frame(0x000, []),
       Frame(0x7FF, [0xFF] * 8), Frame(0x000, [0x00] * 8), Frame(0x2AA, [], remote=True, length=5)]
EXT = [Frame(0x1ABCDEF5, [1, 2, 3], ext=True), Frame(0x00000000, [0x7E], ext=True),
       Frame(0x1FFFFFFF, [], ext=True, remote=True, length=8), Frame(0x0F0F0F0F, [0x80] * 8, ext=True)]


def words(f):
    """a frame as queue 0 and queue 1 carry it"""
    head = [f.length | f.remote << 4 | f.ext << 5]
    ident = [f.ident >> 16, f.ident & 0xFFFF] if f.ext else [f.ident]
    return head + ident + f.data


async def begin(dut, bit, delay=60):
    c = await fresh(dut)
    await c.frame(10, addr=2, words=[0x4CD1, 0])
    bus = can.Bus(delay)
    cocotb.start_soon(can.attach_chip(bus, c))
    await c.run("can", BIT=bit)
    return c, bus


async def heard(c, frames):
    for f in frames:
        assert await c.drain(1, len(words(f)), 700) == words(f), f


async def result(c):
    return (await c.drain(2, 1, 700))[0]


async def give(c, frame):
    """queue holds 16 words, so wait for room"""
    while (await c.status())["queues"] & 1:
        await c.cycles(100)
    await c.push(0, words(frame))


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.01, 0.01])
async def hears(dut, kbit, error):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000, error)
    cocotb.start_soon(node.run())
    frames = STD + EXT if kbit > 250 else [STD[0], EXT[3]]
    for f in frames:
        node.send(f)
    await heard(c, frames)
    await Timer(20e6 / kbit, "ns")
    assert node.sent == frames and node.errors == []
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 500, 250, 125], error=[-0.01, 0.01])
async def sends(dut, kbit, error):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000, error)
    cocotb.start_soon(node.run())
    frames = STD + EXT if kbit > 250 else [STD[0], EXT[3]]
    for f in frames:
        await give(c, f)
        assert await result(c) == 0
    await Timer(5e6 / kbit, "ns")
    assert node.got == frames and node.errors == []
    assert await c.pull(1) == [None], "own frames must not come back"
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(pair=[(Frame(0x554, [1]), Frame(0x555, [2])),
                          (Frame(0x123, [3]), Frame(0x123 << 18, [4], ext=True)),
                          (Frame(0x321, [5]), Frame(0x321, remote=True, length=1)),
                          (Frame(0x1555555E, [6], ext=True), Frame(0x1555555F, [7], ext=True))],
                    chip_wins=[0, 1], kbit=[1000, 250])
async def arbitration(dut, pair, chip_wins, kbit):
    c, bus = await begin(dut, KBIT[kbit])
    first = can.Node(bus, kbit * 1000, -0.004)
    rival = can.Node(bus, kbit * 1000, 0.004)
    cocotb.start_soon(first.run())
    cocotb.start_soon(rival.run())
    best, other = pair
    hers, ours = (other, best) if chip_wins else (best, other)
    opening = Frame(0x010, [0xAA] * 8)
    # both wait for one long frame to end, then start together
    first.send(opening)
    await Timer(20e6 / kbit, "ns")
    rival.send(hers)
    await c.push(0, words(ours))
    assert await result(c) == 0
    await heard(c, [opening, hers])
    await Timer(5e6 / kbit, "ns")
    assert first.got == [best, other]
    assert rival.got == [opening, ours] and rival.sent == [hers]
    assert rival.lost == chip_wins
    assert first.errors == [] and rival.errors == []
    assert (await c.status())["late"] == 0


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def nobody_acks(dut):
    c, bus = await begin(dut, 60)
    node = can.Node(bus, 1e6)
    f = Frame(0x456, [1, 2])
    await c.push(0, words(f))
    # an error flag starts right after a silent ack slot
    while node.rx:
        await Timer(20, "ns")
    size = len(can.stuff(f.bits()))
    levels = await can.play(node, [1] * (size + 20))
    assert levels == can.stuff(f.bits()) + [1, 1] + [0] * 6 + [1] * 12
    cocotb.start_soon(node.run())
    assert await result(c) == 0
    assert node.got == [f]


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def drops_after_32_tries(dut):
    c, bus = await begin(dut, 60)
    node = can.Node(bus, 1e6)
    await c.push(0, words(Frame(0x100, [1])))
    assert await result(c) == 1
    await c.push(0, words(Frame(0x101, [2])))
    cocotb.start_soon(node.run())
    assert await result(c) == 0
    assert node.got == [Frame(0x101, [2])]


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 125])
async def flags_errors(dut, kbit):
    c, bus = await begin(dut, KBIT[kbit])
    node = can.Node(bus, kbit * 1000)
    good = Frame(0x3A5, [0x12, 0x34])
    await Timer(12e6 / kbit, "ns")
    bits = good.bits()
    whole = can.stuff(bits)
    flag = [0] * 6
    # wrong crc, flag comes after ack delimiter
    spoilt = can.stuff(bits[:-1] + [1 - bits[-1]])
    got = await can.play(node, spoilt + [1] * 22)
    assert got == spoilt + [1] * 3 + flag + [1] * 13
    # six equal bits
    got = await can.play(node, whole[:9] + [0] * 6 + [1] * 20)
    assert got[-20:] == flag + [1] * 14
    # low crc delimiter, low ack delimiter, low end of frame
    got = await can.play(node, whole + [0] + [1] * 20)
    assert got[len(whole):] == [0] + flag + [1] * 14
    got = await can.play(node, whole + [1, 1, 0] + [1] * 20)
    assert got[len(whole):] == [1, 0, 0] + flag + [1] * 14
    got = await can.play(node, whole + [1] * 5 + [0] + [1] * 20)
    assert got[len(whole):] == [1, 0, 1, 1, 1, 0] + flag + [1] * 14
    # a frame that just stops
    got = await can.play(node, whole[:20] + [1] * 30)
    assert 0 in got[20:] and got[-13:] == [1] * 13
    assert await c.pull(1) == [None]
    cocotb.start_soon(node.run())
    node.send(good)
    await heard(c, [good])
    assert node.errors == []


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(kbit=[1000, 800, 500, 250, 125, 100, 83.333, 50], error=[0, 0.01])
async def finds_rate(dut, kbit, error):
    c, bus = await begin(dut, 0)
    node = can.Node(bus, kbit * 1000, error)
    if error:
        # noise and a broken frame come first
        await Timer(12e6 / kbit, "ns")
        bits = can.stuff(STD[0].bits())
        await can.play(node, [0, 1, 1] + bits[:30] + [1 - bits[30]] + bits[31:])
        assert await c.pull(1) == [None]
        await Timer(1, "ms")
    cocotb.start_soon(node.run())
    node.send(Frame(0x155, [0x33, 0xF0]))
    node.send(EXT[0])
    await heard(c, [Frame(0x155, [0x33, 0xF0]), EXT[0]])
    assert await c.read(10) == [round(60000 / kbit)]
    await c.push(0, words(EXT[3]))
    assert await result(c) == 0
    await Timer(5e6 / kbit, "ns")
    assert node.got == [EXT[3]] and node.errors == []
    assert (await c.status())["late"] == 0
