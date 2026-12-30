# SPDX-License-Identifier: Apache-2.0
"""our chip as a computer in a network, beside a 10BASE-T port which has talked through a real cable before"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

import eth
import ping
from chip import fresh, program
from test_eth import CRASHES, SENDING, give, some, take

MAC, IP = [2, 0, 0, 0, 0, 1], [10, 0, 0, 2]             # ours, in programs/eth.s
FAR_MAC, FAR_IP = [2, 0, 0, 0, 0, 9], [10, 0, 0, 1]


class Port:
    """a driver for their port, heard holds bytes of each frame behind its start mark"""

    def __init__(self, dut):
        self.dut, self.heard, self.pieces = dut, [], 0

    async def start(self, off=0, flip=0):
        """100 MHz with a period longer by so many ps, and perhaps with both of its wires for hearing swapped"""
        d = self.dut
        d.give.value, d.give_on.value, d.flip.value, d.other_rst_n.value = 0, 0, flip, 0
        cocotb.start_soon(Clock(d.other_clk, 10000 + off, "ps", period_high=5000).start())
        for _ in range(4):
            await FallingEdge(d.other_clk)
        d.other_rst_n.value = 1
        cocotb.start_soon(self.listen())

    async def listen(self):
        d, frame = self.dut, []
        while True:
            await RisingEdge(d.got_now)
            await FallingEdge(d.other_clk)
            while int(d.got_now.value):
                if int(d.got_on.value):
                    frame.append(int(d.got.value))
                else:
                    assert frame[:2] == [0x55, 0xD5]
                    if len(frame) < 2 + 64:         # a network card drops these, a crash leaves some
                        self.pieces += 1
                    else:
                        self.heard.append(frame[2:])
                    frame = []
                await FallingEdge(d.other_clk)

    async def send(self, data):
        d = self.dut
        for byte in [0x55] * 7 + [0xD5] + eth.packet(data):
            d.give.value, d.give_on.value = byte, 1
            await self.took()
        d.give_on.value = 0                     # which ends this frame
        await self.took()

    async def took(self):
        await RisingEdge(self.dut.taken)
        await RisingEdge(self.dut.other_clk)

    async def next(self, us=400):
        """a next frame, whose check sequence has to be right"""
        for _ in range(us):
            if self.heard:
                return self.heard.pop(0)
            await Timer(1, "us")
        raise AssertionError("no frame came")


async def begin(dut, *entries, off=0, flip=0):
    c, port = await fresh(dut), Port(dut)
    await port.start(off, flip)
    prog = program("eth", PULSES=1)             # their timers around link pulses run 16 times as fast
    await c.load(prog)
    for entry in entries:
        await c.go(prog.labels[entry])
    return c, port


@cocotb.test(timeout_time=20, timeout_unit="ms")
@cocotb.parametrize(off=[-1, 1], flip=[0, 1])
async def we_answer_arp_and_ping(dut, off, flip):
    c, port = await begin(dut, "answer", off=off, flip=flip)
    rnd = random.Random(1)
    await port.send(ping.arp(1, FAR_MAC, FAR_IP, [0] * 6, IP, to=ping.BROADCAST))
    assert await port.next() == eth.packet(ping.arp(2, MAC, IP, FAR_MAC, FAR_IP))
    for seq, n in enumerate((56, 0, 1, 212)):
        data = [rnd.getrandbits(8) for _ in range(n)]
        await port.send(ping.echo(8, FAR_MAC, FAR_IP, MAC, IP, data, seq))
        back = await port.next()
        assert back[42:42 + n] == data and back[34] == 0
        assert back == eth.packet(back[:42 + n]) and ping.checksum(back[14:34]) == ping.checksum(back[34:42 + n]) == [0, 0]
    # a ping for another address stays without an answer
    await port.send(ping.echo(8, FAR_MAC, FAR_IP, FAR_MAC, IP, [1, 2, 3]))
    await Timer(200, "us")
    assert not port.heard and not port.pieces and int(dut.crashes.value) == 0 and int(dut.turned.value) == flip
    assert int(dut.link.value) == 1 and (await c.status())["late"] == 0
    dut._log.info("PORT heard 1 answer to arp and 4 to ping")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@cocotb.parametrize(pulses=[1, 2])
async def our_pulses_keep_a_link(dut, pulses):
    """their port wants four pulses at most 24 ms apart, so pulses 32 ms apart must not bring a link"""
    c, port = await fresh(dut), Port(dut)
    await port.start()
    prog = program("eth", PULSES=pulses)
    await c.load(prog)
    await c.go(prog.labels["send"])
    await Timer(6 * pulses, "ms")
    assert int(dut.link.value) == (pulses == 1)
    assert not port.heard and not port.pieces


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def both_send_at_once(dut):
    """both notice a crash, jam, rest and send again, so each frame arrives once"""
    c, port = await begin(dut, "send", "hear")
    before = 0
    for i in range(8):
        ours, theirs = some(60 + 25 * i), some(150 - 10 * i, i)
        await give(c, ours)
        await Timer(9200 + 400 * i, "ns")       # our chip rests for 10.7 us before its first bit
        sent = cocotb.start_soon(port.send(theirs))
        assert await port.next(4000) == eth.packet(ours)
        await sent
        assert await take(c, len(theirs)) == theirs
        while await c.read(SENDING) != [0]:
            await Timer(20, "us")
        crashes, now = int(dut.crashes.value), await c.read(CRASHES, 2)
        dut._log.info(f"ROUND {i} saw {crashes - before} crashes, our chip counts {now[0]} and gave up {now[1]}")
        assert now == [crashes, 0] and not port.heard
        before = crashes
    assert before > 0 and (await c.status())["late"] == 0
    dut._log.info(f"PORT and our chip saw {before} crashes, and all {i + 1} frames of both arrived beside {port.pieces} pieces")
