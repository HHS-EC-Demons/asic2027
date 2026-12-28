# SPDX-License-Identifier: Apache-2.0
"""serial line to a board, our bridge on it, and our chip behind both"""

import fcntl
import glob
import os
import select
import struct
import sys
import termios
import time

BAUD = 3000000
TIOCGSERIAL, TIOCSSERIAL = 0x541E, 0x541F           # linux
TCGETS2, TCSETS2, BOTHER = 0x802C542A, 0x402C542B, 0x1000
IOSSIOSPEED = 0x80085402                            # macos
MAGIC = 0x2027

# what a board pin may show and where a chip input may listen, numbers as in bench.v
SHOW = {"off": 0, "low": 1, "high": 2, "serial": 3, "pin0": 4, "pin1": 5, "pin2": 6, "pin3": 7,
        **{f"uio{i}": 8 + i for i in range(8)}, **{f"uo{i}": 16 + i for i in range(8)}, "flash": 24}
HEAR = {"low": 64, "high": 65, "bridge": 66}
WIRE = {**{f"uio{i}": i for i in range(8)}, **{f"ui{i}": 8 + i for i in range(8)}}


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
        self.set(BAUD)
        termios.tcflush(self.fd, termios.TCIOFLUSH)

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
        termios.tcsetattr(self.fd, termios.TCSANOW,
                          [0, 0, flags | termios.B9600, 0, termios.B9600, termios.B9600, chars])
        if sys.platform == "linux":
            now = list(struct.unpack("IIII20sII", fcntl.ioctl(self.fd, TCGETS2, bytes(44))))
            now[2] = now[2] & ~0x100F | BOTHER
            now[5] = now[6] = baud
            fcntl.ioctl(self.fd, TCSETS2, struct.pack("IIII20sII", *now))
        else:
            fcntl.ioctl(self.fd, IOSSIOSPEED, struct.pack("Q", baud))

    def drain(self):
        termios.tcdrain(self.fd)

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
