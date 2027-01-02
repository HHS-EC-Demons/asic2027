# SPDX-License-Identifier: Apache-2.0
"""serial line to a board, our bridge on it, and our chip behind both"""

import fcntl
import glob
import os
import re
import select
import struct
import subprocess
import sys
import termios
import time

TIOCGSERIAL, TIOCSSERIAL = 0x541E, 0x541F           # linux
TCGETS2, TCSETS2, BOTHER = 0x802C542A, 0x402C542B, 0x1000
IOSSIOSPEED = 0x80085402                            # macos
MAGIC = b"\x20\x27\2"     # and version of our bridge

# what a board pin may show and where a chip input may listen, numbers as in bench.v
SHOW = {"off": 0, "low": 1, "high": 2, "serial": 3, "pin0": 4, "pin1": 5, "pin2": 6, "pin3": 7,
        **{f"uio{i}": 8 + i for i in range(8)}, **{f"uo{i}": 16 + i for i in range(8)}, "flash": 24,
        "frame cs": 25, "frame mosi": 26, "frame sck": 27, **{f"play{i}": 28 + i for i in range(4)}}
HEAR = {"low": 64, "high": 65, "bridge": 66, **{f"play{i}": 68 + i for i in range(4)}}
WIRE = {**{f"uio{i}": i for i in range(8)}, **{f"ui{i}": 8 + i for i in range(8)}, "frame miso": 16}


class Lost(Exception):
    """a board gave no answer or a wrong one"""


class Port:
    """serial device of a laptop or raspberry pi at any rate"""

    gap = 0.05      # seconds a usb bridge may hold bytes back
    wait = 1.0      # seconds until an answer counts as lost
    rest = 0.2      # seconds until our bridge forgets half a command
    long = 1.0      # seconds a program may think about an unknown sender
    span = 1.0      # seconds for a comparison of two clocks

    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        if sys.platform == "linux":
            self.quick()
        self.set(1000000)
        self.tell(termios.tcflush, termios.TCIOFLUSH)

    def tell(self, f, *args):
        try:
            f(self.fd, *args)
        except termios.error as e:
            raise Lost(f"{self.path} gave {e.args[1]}, plug this board in again or name a serial device with --port")

    def quick(self):
        """1 ms instead of 16 ms before a short answer arrives"""
        try:
            now = bytearray(fcntl.ioctl(self.fd, TIOCGSERIAL, bytes(72)))
            now[16:20] = struct.pack("i", struct.unpack("i", now[16:20])[0] | 1 << 13)
            fcntl.ioctl(self.fd, TIOCSSERIAL, bytes(now))
        except OSError:
            pass

    def set(self, baud, bits=8, parity="N", stop=1):
        """new rate and format, once all older bytes are out"""
        self.drain()
        flags = termios.CLOCAL | termios.CREAD | (termios.CS8 if bits == 8 else termios.CS7)
        flags |= {"N": 0, "E": termios.PARENB, "O": termios.PARENB | termios.PARODD}[parity]
        flags |= termios.CSTOPB if stop == 2 else 0
        chars = [b"\0"] * termios.NCCS
        self.tell(termios.tcsetattr, termios.TCSANOW,
                  [0, 0, flags | termios.B9600, 0, termios.B9600, termios.B9600, chars])
        if sys.platform == "linux":
            now = list(struct.unpack("IIII20sII", fcntl.ioctl(self.fd, TCGETS2, bytes(44))))
            now[2] = now[2] & ~0x100F | BOTHER
            now[5] = now[6] = baud
            fcntl.ioctl(self.fd, TCSETS2, struct.pack("IIII20sII", *now))
        else:
            fcntl.ioctl(self.fd, IOSSIOSPEED, struct.pack("Q", baud))

    def drain(self):
        self.tell(termios.tcdrain)

    def write(self, data):
        data = memoryview(bytes(data))
        while data:
            select.select([], [self.fd], [], 1)
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                pass

    def read(self, n, wait):
        """up to n bytes, fewer once no more come for wait seconds"""
        out = b""
        while len(out) < n:
            if not select.select([self.fd], [], [], wait)[0]:
                break
            try:
                more = os.read(self.fd, n - len(out))
            except BlockingIOError:
                continue
            if not more:
                raise Lost(f"{self.path} is gone, plug this board in again")
            out += more
        return out

    def now(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)

    def close(self):
        os.close(self.fd)


def ports():
    """serial devices which may be a board, best guess first"""
    if sys.platform == "linux":
        found = sorted(glob.glob("/dev/serial/by-id/*Digilent*if01*"))
        return found or sorted(glob.glob("/dev/ttyUSB*"))[-1:]
    return sorted(glob.glob("/dev/cu.usbserial-210*1")) or sorted(glob.glob("/dev/cu.usbserial*"))[-1:]


class Bench:
    """bridge of bench.v, with our chip on its other side"""

    def __init__(self, port, log=lambda *a: None):
        self.port = port
        self.log = log
        self.shown = {}

    # ---- commands of our bridge
    def ask(self, data, n, wait=None):
        self.port.write(data)
        got = self.port.read(n, wait or self.port.wait)
        if len(got) < n:
            raise Lost(f"command {data[:1]} gave {len(got)} of {n} bytes, press reset and start again")
        return got

    def say(self, data):
        """a command which gives only its own letter back"""
        got = self.ask(data, 1)
        if got != data[:1]:
            raise Lost(f"command {data[:1]} gave {got}, press reset and start again")

    def hello(self, bauds):
        """who is there, whatever state our bridge was in, at one of these rates"""
        for self.baud in bauds * 3:         # our chip may still hold this line for a while
            self.port.set(self.baud)
            self.port.sleep(self.port.rest)
            while self.port.read(4096, self.port.gap):
                pass
            self.port.write(b"V")
            got = self.port.read(12, self.port.wait)
            if len(got) == 12 and got[:3] == MAGIC:
                _, self.board, self.khz, self.slots, self.pins, commit = struct.unpack(">3sBHBBI", got)
                self.commit = f"{commit:08x}"
                return self
        raise Lost(f"no answer of our bridge, last bytes were {got.hex() or 'none'}, load our bitstream first")

    def show(self, pin, what):
        self.shown[pin] = what
        self.say(bytes([ord("W"), pin, SHOW[what]]))

    def hear(self, wire, pin):
        self.say(bytes([ord("I"), WIRE[wire], HEAR[pin] if pin in HEAR else pin]))

    def join(self, wire, pin):
        """a two way wire of our chip on a board pin"""
        self.hear(wire, pin)
        self.show(pin, wire)

    def free(self):
        """no board pin is driven and no chip input hears one, only our host port stays"""
        for pin, what in list(self.shown.items()):
            if what != "off":
                self.show(pin, "off")
        for i, wire in enumerate(WIRE):
            self.hear(wire, "high" if i < 13 else "bridge")

    def forget(self):
        """same for a board which an older run may have left in any state"""
        self.shown = dict.fromkeys(range(64), "unknown")
        self.free()
        self.reset()

    def levels(self):
        """a bit for each board pin"""
        return int.from_bytes(self.ask(b"L", 8), "big")

    def lend(self, seconds, talk=lambda: None):
        """our chip owns this serial line meanwhile, and talk() uses it from this side"""
        ms = max(1, round(seconds * 1000))
        self.port.write(b"T" + ms.to_bytes(2, "big"))
        self.port.drain()
        out = talk()
        if self.port.read(1, seconds + self.port.wait) != b"T":
            raise Lost("our bridge did not take its line back, press reset and start again")
        return out

    def record(self):
        self.say(b"A")

    def recorded(self, most=4096):
        """levels of uio0 to uio7, ui0 to ui4 and uo0 to uo2 since record(), as clock and levels"""
        n = min(most, int.from_bytes(self.ask(b"N", 2), "big"))
        raw = self.ask(b"D" + n.to_bytes(2, "big"), 4 * n + 1)
        out, t = [], 0
        for since, now in struct.iter_unpack(">HH", raw[:-1]):
            t += since
            out.append((t, now))
        return out

    def play(self, entries):
        """levels of four wires, 3 bytes each as in bench.v, begin at once and last ones stay"""
        self.port.write(b"P" + (len(entries) // 3).to_bytes(2, "big") + entries)
        if self.port.read(1, self.port.wait + 10 * len(entries) / self.baud) != b"P":
            raise Lost("our player took no entries, press reset and start again")
        self.again()

    def again(self):
        """our player goes through its entries once more"""
        self.say(b"G")

    def pace(self, clocks):
        """clocks from one sck edge to a next in each frame from now on"""
        self.say(b"H" + clocks.to_bytes(2, "big"))

    # ---- host port of our chip, as docs/isa.md has it
    def frame(self, data, wait=None):
        data = bytes(data)
        return self.ask(b"S" + len(data).to_bytes(2, "big") + data, len(data), wait)

    def send(self, head, words):
        self.frame(bytes(head) + b"".join((w & 0xFFFF).to_bytes(2, "big") for w in words))

    def fetch(self, head, n):
        """n words, None for each word without a flag"""
        got = self.frame(bytes(head) + bytes(3 * n))[len(head):]
        return [int.from_bytes(got[i + 1:i + 3], "big") if got[i] & 1 else None
                for i in range(0, 3 * n, 3)]

    def part(self, cs, mosi, sck, miso, frames):
        """frames for a part on these pins, none of which reaches our chip, gives what came back"""
        for pin, what in ((cs, "high"), (mosi, "low"), (sck, "low")):
            if self.shown.get(pin) != what:
                self.show(pin, what)
        self.hear("ui5", "high")
        self.hear("frame miso", miso)
        self.show(mosi, "frame mosi")
        self.show(sck, "frame sck")
        self.show(cs, "frame cs")
        got = [self.frame(f) for f in frames]
        self.show(cs, "high")
        self.show(sck, "low")
        self.show(mosi, "low")
        self.hear("frame miso", "bridge")
        self.hear("ui5", "bridge")
        return got

    def reset(self):
        self.say(b"X")

    def start(self, pc=0):
        self.send([0x60], [pc])

    def stop(self, mask=0xFFFF):
        self.send([0x70], [mask])

    def write(self, addr, words):
        self.send([0x20, addr >> 8, addr & 255], words)

    def read(self, addr, n=1):
        return self.fetch([0x30, addr >> 8, addr & 255], n)

    def push(self, q, words):
        self.send([0x40 | q], words)

    def pull(self, q, n=16):
        return [w for w in self.fetch([0x50 | q], n) if w is not None]

    def drain(self, q, n, wait=None):
        """n words of a queue, fewer once none come for wait seconds"""
        out, last, wait = [], self.port.now(), wait or 10 * self.port.gap
        while len(out) < n:
            got = self.pull(q, min(16, n - len(out)))
            out += got
            if got:
                last = self.port.now()
            elif self.port.now() - last > wait:
                break
        return out

    def polynomial(self, slot, value):
        self.send([0xA0, 0, 2 * slot], [value & 0xFFFF, value >> 16])

    def status(self):
        return dict(zip(["alive", "alone", "late", "queues", "irq", "version", "tape"], self.fetch([0x80], 7)))


class Usb:
    """usb sockets of this computer, whose system finds a keyboard by itself"""

    def finds(self, vendor, product, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if (vendor, product) in self.parts():
                return True
            time.sleep(0.2)
        return False

    def parts(self):
        """vendor and product of all parts on its sockets"""
        if sys.platform == "darwin":
            text = subprocess.run(["ioreg", "-p", "IOUSB", "-l", "-w0"], stdout=subprocess.PIPE, text=True).stdout
            seen = [[re.search(rf'"{k}" = (\d+)', part) for k in ("idVendor", "idProduct")]
                    for part in text.split("+-o ")]
            return {tuple(int(v[1]) for v in pair) for pair in seen if all(pair)}
        out = set()
        for d in glob.glob("/sys/bus/usb/devices/*/idVendor"):
            try:
                with open(d) as v, open(d.replace("idVendor", "idProduct")) as p:
                    out.add((int(v.read(), 16), int(p.read(), 16)))
            except OSError:         # part left while we looked
                pass
        return out

    def turn(self, seconds):
        """time for its system to notice keys"""
        time.sleep(seconds)
