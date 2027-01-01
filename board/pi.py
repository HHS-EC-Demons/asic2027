# SPDX-License-Identifier: Apache-2.0
"""pins and buses of a raspberry pi 2 to 5, with python's standard library only"""

import ctypes
import errno
import fcntl
import glob
import mmap
import os
import select
import struct
import subprocess
import tempfile
import time

import look

MODEL = "/proc/device-tree/model"
SELECTS = "/proc/device-tree/soc/spi@7e204000/cs-gpios"
SPI_MODE, SPI_FRAME, I2C_MOVE = 0x40016B01, 0x40206B00, 0x0707
MODES = {"in": 0, "out": 1, "alt": 4}       # alt is alt0, which holds i2c1 and spi0
CHIP_INFO, GET_LINES = 0x8044B401, 0xC250B407       # of linux/gpio.h
LINES = "=64I32sQI20s240sII20si"            # struct gpio_v2_line_request
BOTH_EDGES = 1 << 2 | 1 << 4 | 1 << 5 | 1 << 8      # input, rise, fall, pull up

# reads all pins as fast as this processor can, and keeps each change with its time
WATCH = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#define MOST 400000
static uint64_t when[MOST];
static uint32_t level[MOST];
static uint64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ull + t.tv_nsec;
}
int main(int n, char **arg) {
    int fd = open("/dev/gpiomem", O_RDWR | O_SYNC);
    volatile uint32_t *reg = mmap(0, 4096, PROT_READ, MAP_SHARED, fd, 0);
    if (n < 2 || fd < 0 || reg == MAP_FAILED) return 1;
    cpu_set_t last;
    CPU_ZERO(&last);
    CPU_SET(3, &last);
    sched_setaffinity(0, sizeof last, &last);
    struct sched_param p = {.sched_priority = 50};
    sched_setscheduler(0, SCHED_FIFO, &p);
    mlockall(MCL_CURRENT | MCL_FUTURE);
    for (int i = 0; i < MOST; i++) when[i] = level[i] = 0;
    puts("ready");
    fflush(stdout);
    uint64_t t = now(), end = t + (uint64_t)(atof(arg[1]) * 1e9), worst = 0, before = t, reads = 0;
    int k = 0;
    when[0] = t;
    level[0] = reg[13];
    while (t < end && k < MOST - 1) {
        uint32_t v = reg[13];
        t = now();
        if (t - before > worst) worst = t - before;
        before = t;
        reads++;
        if (v != level[k]) k++, when[k] = t, level[k] = v;
    }
    printf("%llu %llu\n", (unsigned long long)worst, (unsigned long long)reads);
    for (int i = 0; i <= k; i++) printf("%llu %u\n", (unsigned long long)when[i], level[i]);
    return 0;
}
"""


class Missing(Exception):
    """a bus which this computer does not offer"""


def sudo(*words):
    """a command as root, true if this worked"""
    return look.tool(words, root=True)[0] == 0


def found():
    """this computer as a Pi, or None if it is something else"""
    try:
        with open(MODEL) as f:
            name = f.read().strip("\0 \n")
        if name.startswith("Raspberry Pi"):
            return (Pi5 if "Pi 5" in name else Pi)(name)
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
    bus, sda, scl = 1, 2, 3
    one = 18        # pin for sensors on one wire
    swd = 18, 19    # clock and data of a debugger
    knob = 18, 19   # two pins of a knob, a first one moves first as it turns up
    drivers = "linuxgpiod", "bcm2835gpio"       # of openocd which move these pins
    eyes = dict(tx=19, cs=21, mosi=20, sck=18, baud=115200, half=240)       # pins which watch our chip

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
        self.may("dtparam spi=on", "dtparam i2c_arm=on")

    # ---- overlays, which move pins and buses of this computer
    def may(self, *more):
        """overlays our checks may load, all of these go again at our end, but none which somebody else has loaded before"""
        was = [words for _, words in look.overlays()]
        a, b = self.knob
        self.lights = f"ws2812-pio gpio={self.one} num_leds=5"
        self.words = [w for w in (
            *more, f"w1-gpio gpiopin={self.one}", f"dht11 gpiopin={self.one}", self.lights,
            f"gpio-ir gpio_pin={self.one}", f"gpio-ir-tx gpio_pin={self.one}",
            f"rotary-encoder pin_a={b} pin_b={a} relative_axis=1 steps-per-period=4") if w not in was]

    def overlay(self, words):
        """loads one of these unless it is there, gives what dtoverlay said, with 0 as its code if all went well"""
        was, (name, *params) = look.overlays(), words.split()
        if words in [w for _, w in was]:
            return 0, b"there already"
        said = look.tree("dtparam", *params) if name == "dtparam" else look.tree("dtoverlay", name, *params)
        # a list may show other words for it
        self.words += [w for n, w in look.overlays() if (n, w) not in was and w not in self.words and set(params) <= set(w.split())]
        return said

    def remove(self, *words):
        """our own overlays with these words, a later one first, since each number behind it changes"""
        for n, w in sorted(look.overlays(), reverse=True):
            if w in words and w in self.words and look.tree("dtoverlay", "-r", n)[0] != 0:
                raise OSError(f"dtoverlay did not remove {w}, press reset once nobody else works here")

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
        self.close()
        self.remove(*self.words)
        for i, v in enumerate(self.was):
            self.reg[i] = v

    def pace(self):
        """python is slow enough here"""

    def chip(self):
        """number of a gpiochip which holds these pins"""
        return 0

    # ---- buses
    def enable(self):
        """device files for spi0 and i2c1, which some images hide until told"""
        if not os.path.exists("/dev/spidev0.0"):
            self.overlay("dtparam spi=on")
        if not os.path.exists("/dev/i2c-1"):
            self.overlay("dtparam i2c_arm=on")
        self.open_up(["/dev/spidev0.0", "/dev/spidev0.1", "/dev/i2c-1"])

    def open_up(self, files):
        """device files, once these are there, for a user who is not root"""
        sudo("modprobe", "i2c-dev")
        end = time.monotonic() + 3
        while time.monotonic() < end and not all(os.path.exists(f) for f in files):
            time.sleep(0.1)
        time.sleep(0.2)
        for f in files:
            if os.path.exists(f) and not os.access(f, os.R_OK | os.W_OK):
                sudo("chmod", "a+rw", f)

    def close(self):
        """device files, since linux removes no bus while one is open"""
        while self.files:
            os.close(self.files.popitem()[1])

    def release(self):
        """leaves pin one to another driver"""

    def file(self, path):
        if path not in self.files:
            try:
                self.files[path] = os.open(path, os.O_RDWR)
            except FileNotFoundError:
                raise Missing(f"this Raspberry Pi has no {path}")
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
            fcntl.ioctl(self.file(f"/dev/i2c-{self.bus}"), I2C_MOVE, Messages(msgs, len(parts)))
        except OSError as e:
            if e.errno in (errno.EREMOTEIO, errno.EIO, errno.ETIMEDOUT, errno.ENXIO):
                return None
            raise
        return [k.raw for p, k in zip(parts, keep) if isinstance(p, int)]

    # ---- a logic analyser of its own
    def watch(self, talk, seconds=0.8):
        """every change of its pins while talk() runs, as seconds and a bit for each pin"""
        if not self.eye:
            where = tempfile.mkdtemp(prefix="bench")
            with open(os.path.join(where, "watch.c"), "w") as f:
                f.write(WATCH)
            exe = os.path.join(where, "watch")
            code, text = look.tool(["gcc", "-O2", "-o", exe, exe + ".c"], 60)
            if code != 0:
                raise OSError(f"gcc gave {text.decode(errors='replace')[-200:]}")
            self.eye = exe
        p = subprocess.Popen(["sudo", "-n", self.eye, str(seconds)], stdout=subprocess.PIPE, text=True)
        if p.stdout.readline().strip() != "ready":
            raise OSError("no program could read pins, run this as a user with sudo")
        talk()
        worst, reads = p.stdout.readline().split()
        self.sampled = f"{int(reads) / seconds / 1e6:.1f} million reads a second, longest pause {int(worst) / 1000:.1f} us"
        out = [tuple(int(w) for w in s.split()) for s in p.stdout]
        p.wait()
        return [(t / 1e9, v) for t, v in out]


class Pi5(Pi):
    """a raspberry pi 5 whose pins move by its own tool pinctrl, slow but enough for two wires"""

    bus, sda, scl, one = 7, 4, 3, 4
    swd, knob, drivers = (3, 4), (4, 3), ("linuxgpiod",)
    eyes = dict(tx=4, cs=None, mosi=4, sck=3, baud=9600, half=30000)     # its kernel notes an edge up to 50 us late

    def __init__(self, name):
        self.name, self.files, self.latch = name, {}, {}
        self.i2c_words = f"i2c-gpio bus={self.bus} i2c_gpio_sda={self.sda} i2c_gpio_scl={self.scl}"
        self.may()
        self.words.append(self.i2c_words)       # an older run of ours may have left this one

    def tool(self, *words):
        code, text = look.tool(["pinctrl", *words], 5)
        if code != 0:
            raise OSError(f"pinctrl {' '.join(words)} gave {code}, {text.decode(errors='replace')[-200:]}")
        return text.decode().strip()

    def mode(self, g, kind):
        if g in (self.sda, self.scl) and kind != "alt":     # its kernel sets both by itself for i2c
            self.tool("set", str(g), *(["op", "dh" if self.latch.get(g) else "dl"] if kind == "out" else ["ip", "pu"]))

    def put(self, g, v):
        self.latch[g] = v

    def get(self):
        out = 0
        for g in (self.sda, self.scl):
            out |= int(self.tool("lev", str(g)) == "1") << g
        return out

    def pull(self, g):
        self.tool("set", str(g), "pu")

    def free(self):
        for g in (self.sda, self.scl):
            self.mode(g, "in")

    def enable(self):
        """its own i2c bus on both pins, by an overlay"""
        self.overlay(self.i2c_words)
        self.open_up([f"/dev/i2c-{self.bus}"])

    def file(self, path):
        if path not in self.files:
            self.enable()
        return super().file(path)

    def release(self):
        """leaves both pins to another driver"""
        self.close()
        self.remove(*[w for w in self.words if w.startswith("i2c-gpio")])

    def back(self):
        self.close()
        self.remove(*self.words)
        self.free()

    def chip(self):
        """number of a gpiochip which holds these pins, another one on each image"""
        chips, info = sorted(glob.glob("/dev/gpiochip*")), bytearray(68)
        self.open_up(chips)
        for path in chips:
            chip = os.open(path, os.O_RDWR)
            try:
                fcntl.ioctl(chip, CHIP_INFO, info)
            finally:
                os.close(chip)
            if b"pinctrl-rp1" in info[32:64]:
                return int(path[len("/dev/gpiochip"):])
        raise OSError("no gpiochip has label pinctrl-rp1")

    def watch(self, talk):
        """every change of both pins while talk() runs, with times from its kernel"""
        self.release()
        chip = os.open(f"/dev/gpiochip{self.chip()}", os.O_RDWR)
        try:
            ask = bytearray(struct.pack(LINES, self.sda, self.scl, *[0] * 62, b"bench", BOTH_EDGES, 0, b"", b"", 2, 1024, b"", 0))
            fcntl.ioctl(chip, GET_LINES, ask)
            lines = struct.unpack(LINES, ask)[-1]
        finally:
            os.close(chip)
        try:
            now = self.get()
            out = [(time.monotonic(), now)]
            talk()
            time.sleep(0.05)
            while select.select([lines], [], [], 0)[0]:
                raw = os.read(lines, 48 * 64)
                for at in range(0, len(raw), 48):
                    t, kind, pin = struct.unpack_from("=QII", raw, at)
                    now = now | 1 << pin if kind == 1 else now & ~(1 << pin)
                    out.append((t / 1e9, now))
        finally:
            os.close(lines)
        self.sampled = "edges by its kernel"
        return out
