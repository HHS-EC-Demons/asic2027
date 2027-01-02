#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""linux takes our simulated chip for a usb keyboard, since vhci-hcd gives requests of its usb drivers to this script

sudo modprobe vhci-hcd && sudo python3 partners/usb_keys.py "hello from our chip"
Our script plays only a host controller, so it puts these requests on d+ and d- and gives answers back.
"""

import errno
import glob
import os
import select
import socket
import struct
import sys
import time

from piped import CLOCK, Chip

from bits import to_bits                # of test/, since piped.py adds this folder
from usb import ACK, DATA0, DATA1, IN, NAK, OUT, SETUP, STALL, Cable, data, pid, token

BIT, J, K, ZERO = 40, 2, 1, 0           # clocks at 1.5 mbit/s, and levels with d+ on uio0 and d- on uio1
PORT = "/sys/devices/platform/vhci_hcd.0/"
SUBMIT, UNLINK, DONE, UNLINKED, LOW_SPEED = 1, 2, 3, 4, 1
ROWS = {16: "qwertyuiop", 30: "asdfghjkl", 44: "zxcvbnm", 57: " "}      # linux/input-event-codes.h


class Stall(Exception):
    pass


class Host:
    """a low speed host controller with our chip at far end"""

    def __init__(self, chip=None, name="usb_kbd"):
        c = self.chip = chip or Chip()
        c.polynomial(0, 0x14)
        c.uio = ZERO
        c.start(name)
        c.wait(60000)
        assert c.log[-1][1] & 1, "our keyboard did not turn on its pull up"
        c.uio = J
        c.wait(60000)
        self.drive(ZERO, 600000)                        # 10 ms of reset
        self.toggle, self.addr = {}, 0

    def drive(self, level, clocks):
        c = self.chip
        c.run([(clocks, c.ui, level, 3)])

    def say(self, body):
        """a packet with its sync, stuffed bits and end"""
        c, spans, at, ones = self.chip, [(3 * BIT, self.chip.ui, J, 0)], J, 0
        for b in [0] * 7 + [1] + to_bits(body):
            at = at if b else J + K - at
            spans.append((BIT, c.ui, at, 3))
            ones = ones + 1 if b else 0
            if ones == 6:
                at, ones = J + K - at, 0
                spans.append((BIT, c.ui, at, 3))
        c.since(c.now)
        c.run(spans + [(2 * BIT, c.ui, ZERO, 3), (BIT, c.ui, J, 3)])

    def hear(self):
        """a packet of our chip, or none if nothing starts within 18 bit times"""
        c, begun = self.chip, self.chip.now
        c.wait(18 * BIT)
        while c.log[-1][3] & 3:
            c.wait(BIT)
        runs = [(at, out & 3 if oe & 3 == 3 else J) for at, _, out, oe in c.log if at > begun]
        level = [(at, v) for i, (at, v) in enumerate(runs) if v != (runs[i - 1][1] if i else J)]
        if not level:
            return None
        bits = []
        for (at, _), (end, _) in zip(level, level[1:]):
            n = (end - at) / BIT
            assert n == round(n), "an edge of our chip is off"
            bits += [0] + [1] * (round(n) - 1)
        assert [v for _, v in level[-2:]] == [ZERO, J] and level[-1][0] - level[-2][0] == 2 * BIT, "no end of packet"
        return Cable.decode(bits[:-2])

    def give(self, kind, end, payload, which):
        """setup or out, gives what our chip answers"""
        self.say(token(kind, self.addr, end))
        self.say(data(which, payload))
        got = self.hear()
        assert got, "our chip did not answer"
        if got[0] & 15 == STALL:
            raise Stall
        return got[0] & 15

    def take(self, end):
        """in, gives bytes, or none if our chip has nothing to say"""
        self.say(token(IN, self.addr, end))
        got = self.hear()
        assert got, "our chip did not answer"
        which = got[0] & 15
        if which == STALL:
            raise Stall
        if which == NAK:
            return None
        assert got == data(which, got[1:-2]), "our chip sent a wrong crc"
        self.say([pid(ACK)])
        if which != self.toggle.get(end, DATA0):
            return self.take(end)                       # a copy, since our last ack got lost
        self.toggle[end] = which ^ DATA0 ^ DATA1
        return bytes(got[1:-2])

    def control(self, setup, out=b""):
        """a whole control transfer"""
        assert self.give(SETUP, 0, list(setup), DATA0) == ACK
        self.toggle[0], length, got, which = DATA1, setup[6] | setup[7] << 8, b"", DATA1
        if setup[0] & 0x80 and length:
            while len(got) < length:
                part = self.take(0)
                got += part or b""
                if part is not None and len(part) < 8:
                    break
            assert self.give(OUT, 0, [], DATA1) == ACK
            return got
        for i in range(0, len(out), 8):
            assert self.give(OUT, 0, list(out[i:i + 8]), which) == ACK
            which ^= DATA0 ^ DATA1
        while self.take(0) is None:
            pass
        return got

    def strobe(self):
        """a keep alive and a rest of its 1 ms"""
        self.drive(ZERO, 2 * BIT)
        self.drive(J, BIT)
        self.chip.wait(60000 - 3 * BIT)


class Linux:
    """requests of its usb drivers, as drivers/usb/usbip puts them on a stream"""

    def __init__(self, host):
        self.host, self.waiting = host, []
        self.ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with open(PORT + "attach", "w") as f:
            f.write(f"0 {theirs.fileno()} 65538 {LOW_SPEED}")
        theirs.close()
        host.control(bytes([0, 5, 1, 0, 0, 0, 0, 0]))   # vhci-hcd keeps this one request, an address, to itself
        host.addr = 1

    def read(self, n):
        out = b""
        while len(out) < n:
            got = self.ours.recv(n - len(out))
            assert got, "linux closed its end"
            out += got
        return out

    def done(self, seq, status, back=b"", size=None):
        head = struct.pack(">5I5i8x", DONE, seq, 0, 0, 0, status, len(back) if size is None else size, 0, 0, 0)
        self.ours.sendall(head + back)

    def step(self):
        """takes requests which are there, then looks once for a key"""
        while select.select([self.ours], [], [], 0.002)[0]:
            raw = self.read(48)
            kind, seq, _, back, end = struct.unpack(">5I", raw[:20])
            if kind == UNLINK:
                old, = struct.unpack(">I", raw[20:24])
                found = [w for w in self.waiting if w[0] == old]
                self.waiting = [w for w in self.waiting if w[0] != old]
                self.ours.sendall(struct.pack(">5Ii24x", UNLINKED, seq, 0, 0, 0, -errno.ECONNRESET if found else 0))
                continue
            assert kind == SUBMIT
            size, setup = struct.unpack(">i", raw[24:28])[0], raw[40:48]
            out = self.read(size) if not back and size else b""
            if end:
                self.waiting.append((seq, end))
                continue
            try:
                got = self.host.control(setup, out)
                print("linux asks", setup.hex(" "), out.hex(" "), "our chip gives", got.hex(" ") or "an ack", flush=True)
                self.done(seq, 0, got[:size], None if back else size)
            except Stall:
                print("linux asks", setup.hex(" "), "our chip stalls", flush=True)
                self.done(seq, -errno.EPIPE)
        self.host.strobe()
        for seq, end in self.waiting[:1]:
            got = self.host.take(end)
            if got is not None:
                self.waiting.pop(0)
                self.done(seq, 0, got)


def found(linux):
    """a file of events, once linux has made a keyboard"""
    before, events, end = set(glob.glob("/dev/input/event*")), None, time.monotonic() + 30
    while events is None:
        assert time.monotonic() < end, "linux made no keyboard"
        linux.step()
        for path in set(glob.glob("/dev/input/event*")) - before:
            events = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    for _ in range(100):
        linux.step()
    return events


def main(text):
    host = Host()
    linux = Linux(host)
    events = found(linux)
    codes = {code + i: letter for code, row in ROWS.items() for i, letter in enumerate(row)}
    typed = ""

    def hear():
        out = ""
        while select.select([events], [], [], 0)[0]:
            for _, _, kind, code, value in struct.iter_unpack("qqHHi", os.read(events, 24 * 64)):
                out += codes[code] if (kind, value) == (1, 1) else ""
        return out

    for letter in text:
        key = 44 if letter == " " else ord(letter) - ord("a") + 4       # numbers of usb's own table
        for report in [0, 0, key, 0, 0, 0, 0, 0], [0] * 8:
            host.chip.push(0, report)
            for _ in range(12):
                linux.step()
                typed += hear()
    print(f"our chip typed {text!r}, linux got {typed!r}")
    host.chip.pull(1)
    os.write(events, struct.pack("qqHHiqqHHi", 0, 0, 0x11, 1, 1, 0, 0, 0, 0, 0))        # linux turns caps lock's light on
    for _ in range(20):
        linux.step()
    lights = host.chip.pull(1)
    print(f"linux turned a light on, our chip got {lights}, late {host.chip.late()}, wires driven apart {host.chip.clashes}")
    print(f"{host.chip.now * CLOCK / 1e9:.0f} ms of our chip")
    return typed != text or lights[-1:] != [2] or host.chip.late() or host.chip.clashes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
