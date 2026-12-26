# SPDX-License-Identifier: Apache-2.0
"""outside can nodes and bus, written from iso 11898-1, all timing in ps"""

import cocotb
from cocotb.triggers import Event, First, Timer


def crc15(bits):
    c = 0
    for b in bits:
        top = c >> 14 & 1 ^ b
        c = c << 1 & 0x7FFF
        if top:
            c ^= 0x4599
    return [c >> i & 1 for i in range(14, -1, -1)]


def field(v, n):
    return [v >> i & 1 for i in range(n - 1, -1, -1)]


def value(bits):
    v = 0
    for b in bits:
        v = v << 1 | b
    return v


class Frame:
    def __init__(self, ident, data=(), ext=False, remote=False, length=None):
        self.ident, self.data, self.ext, self.remote = ident, list(data), ext, remote
        self.length = len(self.data) if length is None else length

    def bits(self):
        """start of frame to crc, before stuffing"""
        out = [0]
        if self.ext:
            out += field(self.ident >> 18, 11) + [1, 1] + field(self.ident & 0x3FFFF, 18)
            out += [int(self.remote), 0, 0]
        else:
            out += field(self.ident, 11) + [int(self.remote), 0, 0]
        out += field(self.length, 4)
        if not self.remote:
            for b in self.data:
                out += field(b, 8)
        return out + crc15(out)

    def key(self):
        return self.ident, self.ext, self.remote, self.length, tuple(self.data)

    def __eq__(self, other):
        return self.key() == other.key()

    def __repr__(self):
        return f"{self.ident:x} ext {self.ext} rtr {self.remote} len {self.length} {bytes(self.data).hex()}"


def stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            last = 1 - b
            out.append(last)
            run = 1
    return out


class Bus:
    """wired and of all senders, each node is delay away from it"""

    def __init__(self, delay_ns=60):
        self.delay = delay_ns
        self.nodes = []
        self.level = 1

    def attach(self, hear):
        """returns a function a node drives its tx with"""
        node = {"out": 1, "hear": hear}
        self.nodes.append(node)

        async def later(v):
            await Timer(self.delay, "ns")
            node["out"] = v
            level = min(n["out"] for n in self.nodes)
            if level != self.level:
                self.level = level
                await Timer(self.delay, "ns")
                for n in self.nodes:
                    n["hear"](level)

        return lambda v: cocotb.start_soon(later(v))


async def attach_chip(bus, chip, rx=0, tx=0):
    drive = bus.attach(lambda v: chip.set_ui(rx, v))
    last = 1
    while True:
        await chip.dut.uo_out.value_change
        v = chip.uo(tx)
        if v != last:
            last = v
            drive(v)


class CanError(Exception):
    pass
