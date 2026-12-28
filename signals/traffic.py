# SPDX-License-Identifier: Apache-2.0
"""makes traffic of nine protocols, as levels of named wires over time in ns, each from its public description"""

KINDS = {"uart": ("tx",), "spi": ("cs", "mosi", "sck", "miso"), "i2c": ("scl", "sda"), "usb": ("dm", "dp"),
         "eth": ("rd",), "jtag": ("tdo", "tms", "tck", "tdi"), "swd": ("clk", "dio"), "ps2": ("clk", "data"),
         "can": ("rx",)}


class Wires:
    """levels by name over time in ns"""

    def __init__(self, **idle):
        self.t = 2000.0
        self.now = dict(idle)
        self.log = [(0.0, dict(idle))]

    def put(self, **levels):
        change = {k: v for k, v in levels.items() if self.now[k] != v}
        if change:
            self.now.update(change)
            self.log.append((self.t, change))

    def wait(self, ns):
        self.t += ns


def crc(bits, poly, start, width):
    """high bit first, over bits in order of time"""
    c = start
    for b in bits:
        top = (c >> width - 1 & 1) ^ b
        c = c << 1 & (1 << width) - 1
        if top:
            c ^= poly
    return [c >> i & 1 for i in range(width - 1, -1, -1)]


def low(v, n):
    return [v >> i & 1 for i in range(n)]


def high(v, n):
    return low(v, n)[::-1]


def uart(r, baud=115200, flip=0, data=None, gap=(0, 2)):
    w = Wires(tx=1 ^ flip)
    bit = 1e9 / baud
    data = data or [r.randrange(256) for _ in range(30)]
    for b in data:
        for v in [0, *low(b, 8), 1]:
            w.put(tx=v ^ flip)
            w.wait(bit)
        w.wait(bit * r.uniform(*gap))
    return w, data


def spi(r, half=500, mode=0, frames=None):
    pol, pha = mode >> 1, mode & 1
    w = Wires(cs=1, mosi=1, sck=pol, miso=1)
    frames = frames or [[(r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 5))] for _ in range(6)]
    w.wait(1000)
    for f in frames:
        w.put(cs=0)
        w.wait(half)
        for a, b in f:
            for i in reversed(range(8)):
                if pha:
                    w.put(sck=1 - pol)
                w.put(mosi=a >> i & 1)
                w.wait(15)
                w.put(miso=b >> i & 1)
                w.wait(half - 15)
                w.put(sck=pol if pha else 1 - pol)
                w.wait(half)
                if not pha:
                    w.put(sck=pol)
        w.wait(half)
        w.put(cs=1)
        w.wait(half * 4)
    return w, [a for f in frames for a, _ in f]


def i2c(r, khz=100, messages=None):
    w = Wires(scl=1, sda=1)
    q = 1e6 / khz / 4
    messages = messages or [[(0xA0, 0)] + [(r.randrange(256), 0) for _ in range(3)] for _ in range(4)]
    for m in messages:
        w.put(sda=0)
        w.wait(2 * q)
        w.put(scl=0)
        for b, ack in m:
            for v in [*high(b, 8), ack]:
                w.wait(q)
                w.put(sda=v)
                w.wait(q)
                w.put(scl=1)
                w.wait(2 * q)
                w.put(scl=0)
        w.wait(q)
        w.put(sda=0)
        w.wait(q)
        w.put(scl=1)
        w.wait(2 * q)
        w.put(sda=1)
        w.wait(8 * q)
    return w, messages
