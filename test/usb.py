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
