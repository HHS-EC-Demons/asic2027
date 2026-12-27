# SPDX-License-Identifier: Apache-2.0
"""other flexray nodes on one channel by version 2.1a of their specification, times in ps"""

import cocotb
from cocotb.triggers import First, Timer

from board import UI, UO, now
from chip import CLK_PS

RXD, TXD, TXEN = UI, UO, UO + 1
BIT = 100000
SEED = {"a": 0xFEDCBA, "b": 0xABCDEF}


def crc(value, count, poly, size, reg):
    for i in reversed(range(count)):
        flip = reg >> size - 1 ^ value >> i & 1
        reg = (reg << 1 ^ (poly if flip else 0)) & (1 << size) - 1
    return reg


def frame(slot, data=b"", cycle=0, sync=0, null=0, spoil=0):
    """header and payload, a sync frame starts a network too"""
    head = sync * 3 << 18 | slot << 7 | len(data) // 2
    check = crc(head, 20, 0x385, 11, 0x1A) ^ spoil
    return ((1 - null) << 37 | head << 17 | check << 6 | cycle).to_bytes(5, "big") + bytes(data)


def words(body):
    """how a host and our chip hand frames over"""
    body += b"\0"
    return [a << 8 | b for a, b in zip(body[::2], body[1::2])]


def bits(body, channel="a", spoil=0, start=9):
    check = crc(int.from_bytes(body, "big"), 8 * len(body), 0x5D6DCB, 24, SEED[channel]) ^ spoil
    out = [0] * start + [1]
    for v in body + check.to_bytes(3, "big"):
        out += [1, 0] + [v >> i & 1 for i in reversed(range(8))]
    return out + [0, 1]


class Bus:
    """rxd is low while anyone sends a 0, our own bits come back 100 ns later"""

    def __init__(self, board, rate=1, skew=0):
        self.b, self.bit, self.skew = board, BIT * rate, skew * 1000
        self.end = 0
        cocotb.start_soon(self.echo())

    async def echo(self):
        async def later(v):
            await Timer(BIT, "ps")
            self.b.drive(RXD, v, "echo")

        while True:
            await First(self.b.moved[TXD].wait(), self.b.moved[TXEN].wait())
            cocotb.start_soon(later(0 if self.b.level[TXEN] == self.b.level[TXD] == 0 else None))

    async def say(self, out):
        """falls come on time, rises may be off by skew"""
        start, last = now(), 1
        for i, v in enumerate([*out, 1]):
            if v != last:
                await Timer(max(1, round(start + i * self.bit + (self.skew if v else 0) - now())), "ps")
                self.b.drive(RXD, None if v else 0, "far")
                last = v
        await Timer(max(1, round(start + len(out) * self.bit - now())), "ps")

    async def hear(self):
        """start and bits of a frame from our chip, which holds txen low from first to last bit"""
        await self.b.fall(TXEN)
        start, out = now(), []
        assert self.b.since[TXD] == start
        await Timer(3 * CLK_PS, "ps")
        while not self.b.level[TXEN]:
            self.b.still(TXD, 49)
            out.append(self.b.level[TXD])
            await Timer(6 * CLK_PS, "ps")
        assert self.b.since[TXEN] - start == len(out) * 6 * CLK_PS
        return start, out
