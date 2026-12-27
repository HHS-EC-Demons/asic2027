# SPDX-License-Identifier: Apache-2.0
"""far end of a maple bus, wires a and b move one step apart, 160 ns in a console and 250 ns in a device"""

import re
from functools import reduce
from operator import xor

from cocotb.triggers import First, Timer

from board import now

A, B = 0, 1


def packet(to, by, command, data=()):
    """bytes on a wire, size in words of 4 bytes comes first and a checksum last"""
    b = [len(data) // 4, by, to, command, *data]
    return b + [reduce(xor, b)]


def read(moves):
    """bytes of a packet from time and levels at each change, a fall on one wire takes a bit from its other wire"""
    falls, was, last = "", (1, 1), [0, 0]
    for t, level in moves:
        for w in (A, B):
            if level[w] != was[w]:
                assert t - last[w] >= 225000, f"wire {w} moved twice within 225 ns"
                assert t - last[1 - w] >= 125000, "both wires moved within 125 ns"
                last[w] = t
                if not level[w]:
                    falls += "abAB"[w + 2 * level[1 - w]]
        was = level
    whole = re.fullmatch("Ab{4}((?:B?(?:[aA][bB]){4})*)Baa", falls)
    assert whole and was == (1, 1), falls
    return [int("".join("01"[i.isupper()] for i in b), 2) for b in re.findall("B?((?:[aA][bB]){4})", whole[1])]


class Far:
    def __init__(self, board, step, gap=0):
        self.b, self.step, self.gap = board, step, gap

    async def move(self, wire, v, steps=1):
        self.b.drive(wire, v)
        await Timer(self.step * steps, "ns")

    async def say(self, data, whole=True):
        """a start, bits which take turns on both wires, and an end"""
        self.b.drive(A, 1)
        await self.move(B, 1)
        await self.move(A, 0)
        for _ in range(4):
            await self.move(B, 0, 2)
            await self.move(B, 1, 2)
        await self.move(A, 1)
        clock, bit = A, B
        for i, v in enumerate(data):
            if self.gap and i % 16 == 4:
                await self.move(B, 1, 2)
                await Timer(self.gap, "ns")
            for k in reversed(range(8)):
                await self.move(bit, v >> k & 1)
                await self.move(clock, 0)
                await self.move(bit, 1)
                clock, bit = bit, clock
        if whole:
            await self.move(B, 1, 2)
            await self.move(B, 0)
            for _ in range(2):
                await self.move(A, 0, 2)
                await self.move(A, 1, 2)
        await self.move(B, 1)
        self.b.drive(A, None)
        self.b.drive(B, None)

    async def hear(self, limit=1000):
        """bytes of a next packet once both wires rest for 2 us, or None after limit us"""
        moves = []
        while True:
            t, wait = now(), 2 if moves else limit
            await First(self.b.moved[A].wait(), self.b.moved[B].wait(), Timer(wait, "us"))
            if now() - t >= wait * 1000000:
                return read(moves) if moves else None
            moves.append((now(), (self.b.level[A], self.b.level[B])))
