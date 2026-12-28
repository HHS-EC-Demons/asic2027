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


def usb(r, rest=1, count=6, gap_us=(3, 900), speed=1.5e6):
    """low speed, d- high at rest, keep alives every 1 ms and whole transactions between them"""
    w = Wires(dp=0, dm=1)
    bit = 1e9 / speed

    def line(j):        # j is rest level
        w.put(dp=1 - j, dm=j)

    def end():
        w.put(dp=0, dm=0)
        w.wait(2 * bit)
        line(1)
        w.wait(bit)

    def packet(pid, body=()):
        bits = [0] * 7 + [1] + low(pid | (pid ^ 15) << 4, 8) + list(body)
        level, ones = 1, 0
        for b in bits:
            level ^= 1 - b
            line(level)
            w.wait(bit)
            ones = ones + 1 if b else 0
            if ones == 6:
                level ^= 1
                line(level)
                w.wait(bit)
                ones = 0
        end()

    def token(pid, addr, ep):
        bits = low(addr, 7) + low(ep, 4)
        packet(pid, bits + [1 - b for b in crc(bits, 0x05, 0x1F, 5)])

    def data(pid, payload):
        bits = [b for v in payload for b in low(v, 8)]
        packet(pid, bits + [1 - b for b in crc(bits, 0x8005, 0xFFFF, 16)])
    said = []
    frame = r.uniform(100e3, 900e3) if rest else 0
    w.wait(frame)
    for i in range(count):
        end()               # keep alive
        w.wait(r.uniform(3e3, 60e3))
        if i % 3 == 0:
            setup = [0x80, 6, 0, 1, 0, 0, 18, 0]
            token(0xD, 0, 0)
            w.wait(2 * bit)
            data(0x3, setup)
            w.wait(4 * bit)
            packet(0x2)
            said += [("setup", 0, 0), ("data", setup), ("ack",)]
        else:
            token(0x9, 5, 1)
            w.wait(5 * bit)
            payload = [r.randrange(256) for _ in range(4)]
            data(0xB, payload)
            w.wait(4 * bit)
            packet(0x2)
            said += [("in", 5, 1), ("data", payload), ("ack",)]
        w.wait(1e6 - w.t % 1e6)
    return w, said


def eth(r, frames=None, pulses=0, gap_us=(20, 200), jitter=0):
    """10base-t after a receiver, low at rest, a 1 rises in its middle, each edge up to jitter ns off"""
    w = Wires(rd=0)
    half = 50.0

    def bit(b):
        t = w.t
        for i, level in enumerate((1 - b, b)):
            w.t = t + i * half + r.uniform(-jitter, jitter)
            w.put(rd=level)
        w.t = t + 2 * half
    frames = frames or [[0xFF] * 6 + [2, 0, 0, 0, 0, i] + [8, 6] + [r.randrange(256) for _ in range(46)]
                        for i in range(4)]
    for _ in range(pulses):
        w.put(rd=1)
        w.wait(100)
        w.put(rd=0)
        w.wait(16e6)
    w.wait(2000)
    for f in frames:
        bits = [b for v in f for b in low(v, 8)]
        check = [1 - b for b in crc(bits, 0x04C11DB7, 0xFFFFFFFF, 32)]
        for b in [1, 0] * 31 + [1, 1] + bits + check:
            bit(b)
        w.put(rd=1)
        w.wait(300)
        w.put(rd=0)
        w.wait(r.uniform(*gap_us) * 1000)
    return w, frames
