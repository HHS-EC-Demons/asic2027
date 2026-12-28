# SPDX-License-Identifier: Apache-2.0
"""pins and buses of a raspberry pi 2, 3 or 4, with python's standard library only"""

import ctypes
import errno
import fcntl
import mmap
import os
import struct
import subprocess
import tempfile
import time

MODEL = "/proc/device-tree/model"
SELECTS = "/proc/device-tree/soc/spi@7e204000/cs-gpios"
SPI_MODE, SPI_FRAME, I2C_MOVE = 0x40016B01, 0x40206B00, 0x0707
MODES = {"in": 0, "out": 1, "alt": 4}       # alt is alt0, which holds i2c1 and spi0

def sudo(*words):
    """a command as root, true if this worked"""
    return subprocess.run(["sudo", "-n", *words], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def found():
    """this computer as a Pi, or None if it is something else"""
    try:
        with open(MODEL) as f:
            name = f.read().strip("\0 \n")
        if name.startswith("Raspberry Pi") and "Pi 5" not in name:
            return Pi(name)
    except OSError:
        pass
    return None


class Message(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16),
                ("buf", ctypes.c_void_p)]


class Messages(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(Message)), ("n", ctypes.c_uint32)]


class Pi:
    real = True
    khz = 100       # i2c rate its kernel uses unless told otherwise

    def __init__(self, name):
        self.name = name
        fd = os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC)
        self.map = mmap.mmap(fd, 4096)
        os.close(fd)
        self.reg = (ctypes.c_uint32 * 1024).from_buffer(self.map)
        self.new = any(w in name for w in ("Pi 4", "Compute Module 4"))
        self.was = [self.reg[i] for i in range(3)]
        self.files = {}
        self.eye = None

    # ---- pins
    def mode(self, g, kind):
        if kind == "alt" and g in (7, 8) and os.path.exists(SELECTS):
            self.put(g, 1)          # its kernel moves these two as plain outputs
            kind = "out"
        at, by = divmod(g, 10)
        self.reg[at] = self.reg[at] & ~(7 << 3 * by) | MODES[kind] << 3 * by

    def put(self, g, v):
        self.reg[7 if v else 10] = 1 << g

    def get(self):
        return self.reg[13]

    def pull(self, g):
        """weak pull up"""
        if self.new:
            at, by = 57 + g // 16, 2 * (g % 16)
            self.reg[at] = self.reg[at] & ~(3 << by) | 1 << by
        else:
            self.reg[37] = 2
            time.sleep(0.0001)
            self.reg[38] = 1 << g
            time.sleep(0.0001)
            self.reg[37] = 0
            self.reg[38] = 0

    def free(self):
        """no pin of this computer drives a wire"""
        for g in range(2, 28):
            self.mode(g, "in")
            self.pull(g)

    def back(self):
        """pins do again what they did before"""
        for i, v in enumerate(self.was):
            self.reg[i] = v

    def pace(self):
        """python is slow enough here"""

    # ---- buses
    def enable(self):
        """device files for spi0 and i2c1, which some images hide until told"""
        if not os.path.exists("/dev/spidev0.0"):
            sudo("dtparam", "spi=on")
        if not os.path.exists("/dev/i2c-1"):
            sudo("dtparam", "i2c_arm=on")
            sudo("modprobe", "i2c-dev")
        end = time.monotonic() + 3
        while time.monotonic() < end and not (os.path.exists("/dev/spidev0.0") and os.path.exists("/dev/i2c-1")):
            time.sleep(0.1)
        time.sleep(0.2)
        for f in ("/dev/spidev0.0", "/dev/spidev0.1", "/dev/i2c-1"):
            if os.path.exists(f) and not os.access(f, os.R_OK | os.W_OK):
                sudo("chmod", "a+rw", f)

    def file(self, path):
        if path not in self.files:
            self.files[path] = os.open(path, os.O_RDWR)
        return self.files[path]

    def spi(self, data, hz, mode=0, ce=0):
        """one frame by its own spi controller"""
        fd, n = self.file(f"/dev/spidev0.{ce}"), len(data)
        fcntl.ioctl(fd, SPI_MODE, struct.pack("B", mode))
        out, got = ctypes.create_string_buffer(bytes(data), n), ctypes.create_string_buffer(n)
        fcntl.ioctl(fd, SPI_FRAME, struct.pack("QQIIHBBBBBB", ctypes.addressof(out), ctypes.addressof(got),
                                               n, int(hz), 0, 8, 0, 0, 0, 0, 0))
        return got.raw

    def i2c(self, addr, *parts):
        """one transfer by its own i2c controller, parts are bytes to write or a number of bytes to read

        gives bytes of every read, or None if nobody answered
        """
        keep = [ctypes.create_string_buffer(p if isinstance(p, int) else bytes(p),
                                            p if isinstance(p, int) else len(p)) for p in parts]
        msgs = (Message * len(parts))(*[Message(addr, int(isinstance(p, int)), len(k), ctypes.addressof(k))
                                        for p, k in zip(parts, keep)])
        try:
            fcntl.ioctl(self.file("/dev/i2c-1"), I2C_MOVE, Messages(msgs, len(parts)))
        except OSError as e:
            if e.errno in (errno.EREMOTEIO, errno.EIO, errno.ETIMEDOUT, errno.ENXIO):
                return None
            raise
        return [k.raw for p, k in zip(parts, keep) if isinstance(p, int)]
