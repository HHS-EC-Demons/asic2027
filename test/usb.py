# SPDX-License-Identifier: Apache-2.0
"""outside end of a usb 1.1 or 2.0 cable, written from chapters 7, 8 and 9, all timing in ps"""

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

OUT, IN, SOF, SETUP = 0x1, 0x9, 0x5, 0xD
DATA0, DATA1 = 0x3, 0xB
ACK, NAK, STALL = 0x2, 0xA, 0xE


def pid(p):
    return p | (~p & 15) << 4


def crc(bits, poly, n):
    """high bit first long division as chapter 8 draws it, remainder inverted"""
    r = (1 << n) - 1
    for b in bits:
        top = r >> (n - 1) & 1 ^ b
        r = r << 1 & (1 << n) - 1
        if top:
            r ^= poly
    r ^= (1 << n) - 1
    return [r >> i & 1 for i in range(n - 1, -1, -1)]


def to_bits(data):
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits), 8)]


def token(p, addr, end):
    bits = [addr >> i & 1 for i in range(7)] + [end >> i & 1 for i in range(4)]
    return [pid(p)] + to_bytes(bits + crc(bits, 0x05, 5))


def data(p, payload):
    return [pid(p)] + list(payload) + to_bytes(crc(to_bits(payload), 0x8005, 16))


def now():
    return get_sim_time("ps")


class UsbError(Exception):
    pass


class Cable:
    """d+ and d- between chip and this model, with pull resistors"""

    def __init__(self, chip, low=True, error=0.0, pull=None, dp=0, dm=1):
        self.chip, self.low, self.dp, self.dm = chip, low, dp, dm
        self.bit = round((1e12 / 1.5e6 if low else 1e12 / 12e6) * (1 + error))
        self.ideal = 1e12 / 1.5e6 if low else 1e12 / 12e6
        self.pull = pull if pull else lambda: True      # is a device pull up on
        self.mine = None                                # what this model drives
        self.state = None
        self.moved = Event()
        self.log = []
        self.eop = 0            # when an end of packet last returned to j
        self.clash = 0

    # j and k swap meaning between speeds
    def level(self, name):
        return {"J": (0, 1) if self.low else (1, 0), "K": (1, 0) if self.low else (0, 1),
                "0": (0, 0)}[name]

    def name(self, lv):
        return {self.level("J"): "J", self.level("K"): "K", (0, 0): "0", (1, 1): "1"}[lv]

    def theirs(self):
        oe = int(self.chip.dut.uio_oe.value)
        out = int(self.chip.dut.uio_out.value)
        on = oe >> self.dp & 1, oe >> self.dm & 1
        if on == (0, 0):
            return None
        if on != (1, 1):
            raise UsbError("only one of two wires is driven")
        return out >> self.dp & 1, out >> self.dm & 1

    def settle(self):
        them = self.theirs()
        if them and self.mine and them != self.mine:
            self.clash += 1
        lv = self.mine or them or (self.level("J") if self.pull() else (0, 0))
        if lv != self.state:
            self.state = lv
            self.chip.set_uio(self.dp, lv[0])
            self.chip.set_uio(self.dm, lv[1])
            if self.log and self.log[-1][0] == now():
                self.log.pop()
            self.log.append((now(), self.name(lv)))
            self.moved.set()

    async def run(self):
        d = self.chip.dut
        self.settle()
        while True:
            await First(d.uio_oe.value_change, d.uio_out.value_change, d.uo_out.value_change)
            self.settle()

    def drive(self, name):
        self.mine = None if name is None else self.level(name)
        self.settle()

    async def say(self, body, sync=8, cut=None, stuffing=True):
        """send a packet, sync may lose bits, cut ends it after that many bits"""
        bits = [0] * (sync - 1) + [1] + to_bits(body)
        out, ones = [], 0
        for b in bits[:cut]:
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6 and stuffing:
                out.append(0)
                ones = 0
        at = "J"
        for b in out:
            if not b:
                at = "K" if at == "J" else "J"
            self.drive(at)
            await Timer(self.bit, "ps")
        self.drive("0")
        await Timer(2 * self.bit, "ps")
        self.drive("J")
        self.eop = now()
        await Timer(self.bit, "ps")
        self.drive(None)

    async def strobe(self):
        """low speed keep alive"""
        self.drive("0")
        await Timer(2 * self.bit, "ps")
        self.drive("J")
        self.eop = now()
        await Timer(self.bit, "ps")
        self.drive(None)

    async def reset(self, us):
        self.drive("0")
        await Timer(us, "us")
        self.drive(None)
        self.eop = now()

    async def change(self, limit):
        self.moved.clear()
        await First(self.moved.wait(), Timer(max(1, round(limit)), "ps"))
        return self.moved.is_set()

    async def hear(self, limit=18, spread=0.015):
        """a packet from chip, or none if nothing starts within limit bit times"""
        end = now() + limit * self.ideal
        while self.name(self.state) != "K":
            if now() >= end or not await self.change(end - now()):
                return None
        start = last = now()
        self.start = start
        bits, total = [], 0
