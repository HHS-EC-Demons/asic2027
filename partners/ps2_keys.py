#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""linux takes our simulated chip for a ps/2 keyboard, since its driver userio gives bytes of its keyboard driver atkbd to this script

sudo modprobe userio && sudo python3 partners/ps2_keys.py "hello from our chip"
Our script plays a ps/2 port on both wires, and what a keyboard has to answer comes from a host of our chip.
Linux gives a keyboard 200 ms for an answer, so our chip runs at 20 MHz here, which takes fewer steps to simulate.
"""

import glob
import os
import select
import struct
import sys
import time

from piped import Chip

MHZ = 20
CLK, DATA, STEP = 2, 3, 5 * MHZ        # wires on uio, and 5 us in clocks
REGISTER, SET_TYPE, SEND, SERIO_8042 = 0, 1, 2, 1           # linux/userio.h and linux/serio.h
ROWS = {16: "qwertyuiop", 30: "asdfghjkl", 44: "zxcvbnm", 57: " "}      # linux/input-event-codes.h
CODES = dict(zip("abcdefghijklmnopqrstuvwxyz ", bytes.fromhex(          # scan code set 2
    "1c32212324 2b3433433b 424b3a3144 4d152d1b2c 3c2a1d2235 1a29")))


class Port:
    """a ps/2 host, which reads data as our chip's clock falls"""

    def __init__(self):
        self.chip, self.bits, self.got, self.seen = Chip(), [], [], 0
        self.chip.uio = 0xFF
        self.chip.start("ps2_device", LOW=30 * MHZ, QUARTER=15 * MHZ)
        self.wait(100)

    def pull(self, clk, data):
        """holds a wire low, or lets go"""
        low = (not clk) << CLK | (not data) << DATA
        self.chip.uio, self.chip.held = 0xFF & ~low, low

    def falls(self):
        """data at each fall of our chip's clock since we looked last, and during one more step"""
        c, out = self.chip, []
        c.wait(STEP)
        log = c.since(self.seen)
        for (_, _, _, was), (at, _, _, oe) in zip(log, log[1:]):
            if at > self.seen and oe >> CLK & 1 and not was >> CLK & 1:
                out.append(0 if oe >> DATA & 1 else 1)
        self.seen = c.now
        return out

    def wait(self, us, first=False):
        """hears bytes of our chip, or only a first one"""
        rest, end = 0, self.chip.now + us * MHZ
        while not (first and self.got) and (self.chip.now < end or self.bits and rest < 40):
            more = self.falls()
            rest = 0 if more else rest + 1
            self.bits += more
            if len(self.bits) >= 11:
                start, *bits, parity, stop = self.bits[:11]
                assert start == 0 and stop == 1 and (sum(bits) + parity) % 2, "a wrong frame"
                self.got.append(sum(b << i for i, b in enumerate(bits)))
                self.bits = self.bits[11:]
        assert not self.bits, "a frame stopped half way"

    def send(self, byte):
        """a byte to our chip, which gives a clock for each bit"""
        self.wait(0)
        self.pull(0, 1)
        for _ in range(22):
            self.falls()
        self.pull(0, 0)
        self.falls()
        self.pull(1, 0)
        bits = [byte >> i & 1 for i in range(8)]
        for v in [*bits, 1 - sum(bits) % 2, 1]:
            self.clock()
            self.pull(1, v)
        assert self.clock() == [0], "our chip did not take a byte"
        self.pull(1, 1)

    def clock(self):
        for _ in range(3000):
            if more := self.falls():
                return more
        raise AssertionError("our chip gives no clock")


class Keyboard:
    """what a keyboard answers, by our chip's host"""

    def __init__(self, port):
        self.port, self.last, self.lights = port, 0, None

    def answer(self):
        """a first byte our chip sends back"""
        for _ in range(40):
            self.step()
            self.port.wait(50, first=True)
            if self.port.got:
                break

    def step(self):
        for word in self.port.chip.pull(1, 4):
            assert word < 0x100, "our chip saw a wrong parity"
            last, self.last = self.last, 0
            if last == 0xED:
                self.lights = word
            elif not last:
                self.last = word if word in (0xED, 0xF0, 0xF3) else 0
            self.port.chip.push(0, [0xFA] + ([0xAB, 0x83] if (last, word) == (0, 0xF2) else [0xAA] if (last, word) == (0, 0xFF) else []))


def main(text):
    before = set(glob.glob("/dev/input/event*"))
    port = Port()
    keyboard, linux = Keyboard(port), os.open("/dev/userio", os.O_RDWR | os.O_NONBLOCK)
    os.write(linux, bytes([SET_TYPE, SERIO_8042]))
    os.write(linux, bytes([REGISTER, 0]))

    def step(wait=0.002):
        if select.select([linux], [], [], wait)[0]:
            for byte in os.read(linux, 16):
                begun = time.monotonic()
                port.send(byte)
                keyboard.answer()
                print(f"linux sent {byte:02x}, our chip answers {bytes(port.got).hex(' ')} after {1000 * (time.monotonic() - begun):.0f} ms", flush=True)
                give()
        keyboard.step()
        port.wait(100)
        give()

    def give():
        while port.got:
            os.write(linux, bytes([SEND, port.got.pop(0)]))

    events, end = None, time.monotonic() + 30
    while events is None:
        assert time.monotonic() < end, "linux made no keyboard"
        step()
        for path in set(glob.glob("/dev/input/event*")) - before:
            events = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    for _ in range(300):
        step()
    codes = {code + i: letter for code, row in ROWS.items() for i, letter in enumerate(row)}
    typed = ""
    for letter in text:
        port.chip.push(0, [CODES[letter], 0xF0, CODES[letter]])         # pressed, then let go
        for _ in range(35):
            step(0)
        while select.select([events], [], [], 0.01)[0]:
            for _, _, kind, code, value in struct.iter_unpack("qqHHi", os.read(events, 24 * 64)):
                typed += codes[code] if (kind, value) == (1, 1) else ""
    print(f"our chip typed {text!r}, linux got {typed!r}")
    os.write(events, struct.pack("qqHHiqqHHi", 0, 0, 0x11, 1, 1, 0, 0, 0, 0, 0))        # linux turns caps lock's light on
    for _ in range(300):
        step()
    c = port.chip
    print(f"linux turned a light on, our keyboard got {keyboard.lights}, late {c.late()}, wires driven apart {c.clashes}")
    print(f"{c.now / MHZ / 1000:.0f} ms of our chip")
    return typed != text or keyboard.lights != 4 or c.late() or c.clashes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
