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


class Length(Wires):
    """a wave without its levels, for which only its length counts"""

    def put(self, **levels):
        pass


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


def spi(r, half=500, mode=0, frames=None, together=False):
    """together, select rises with a last clock edge, as on some real buses"""
    pol, pha = mode >> 1, mode & 1
    w = Wires(cs=1, mosi=1, sck=pol, miso=1)
    frames = frames or [[(r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 5))] for _ in range(6)]
    w.wait(1000)
    for f in frames:
        w.put(cs=0)
        w.wait(half)
        for n, (a, b) in enumerate(f, 1):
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
                    w.put(sck=pol, **({"cs": 1} if together and n == len(f) and not i else {}))
        w.wait(half)
        w.put(cs=1)
        w.wait(half * 4)
    return w, [a for f in frames for a, _ in f]


def i2c(r, khz=100, messages=None, again=()):
    """messages whose numbers are in again begin without a stop before them"""
    w = Wires(scl=1, sda=1)
    q = 1e6 / khz / 4
    messages = messages or [[(0xA0, 0)] + [(r.randrange(256), 0) for _ in range(3)] for _ in range(4)]
    for i, m in enumerate(messages):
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
        w.put(sda=int(i + 1 in again))
        w.wait(q)
        w.put(scl=1)
        w.wait(2 * q)
        if i + 1 not in again:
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


def jtag(r, half=500, idcode=0x4BA00477, reset=6, scans=3, fill=1, switch=0, rest=0, after=20):
    """rest is where a clock rests, after is how long tms and tdi lag a fall in ns"""
    w = Wires(tck=rest, tms=1, tdi=1, tdo=1)
    high, held = [rest], [1]

    def fall(**moves):
        """a clock falls, then a host and a device each move their wires"""
        if high[0]:
            w.put(tck=0)
        high[0] = 0
        t = w.t
        for d, move in sorted([(after, moves), (12, {"tdo": held[0]})], key=lambda x: x[0]):
            w.wait(t + d - w.t)
            w.put(**move)
        w.wait(t + 20 - w.t)

    def clock(tms, tdi=1, tdo=None):
        fall(tms=tms, tdi=tdi)
        w.wait(half)
        w.put(tck=1)
        w.wait(half)
        high[0] = 1
        held[0] = 1 if tdo is None else tdo

    def scan(send, back, first):
        """from idle through a scan and back to idle"""
        for i, tms in enumerate(first):
            clock(tms, tdo=back[0] if i == len(first) - 1 else None)
        for i, b in enumerate(send):
            last = i == len(send) - 1
            clock(int(last), b, None if last else back[i + 1])
        clock(1)
        clock(0)
    w.wait(3000)
    if switch:
        for b in [1] * 52 + low(0xE73C, 16):
            clock(b)
    for _ in range(reset):
        clock(1)
    clock(0)
    said = []
    for i in range(scans):
        send = [fill] * 32
        scan(send, low(idcode, 32), [1, 0, 0])
        said.append(idcode)
        ir = low(0b1010 if i % 2 else 0b1110, 4)
        scan(ir, [1, 0, 0, 0], [1, 1, 0, 0])
        if i % 2 == 0:              # back to its id register
            for _ in range(5):
                clock(1)
            clock(0)
        if not rest:
            fall()
        w.wait(r.uniform(1e3, 3e4))
    return w, said


def swd(r, half=500, idcode=0x2BA01477, switch=1, more=4):
    w = Wires(clk=0, dio=1)

    def host(b):
        w.put(dio=b)
        w.wait(half)
        w.put(clk=1)
        w.wait(half)
        w.put(clk=0)
        w.wait(10)

    def target(b):
        """a target changes its line after a rise"""
        w.wait(half)
        w.put(clk=1)
        w.wait(15)
        w.put(dio=b)
        w.wait(half - 15)
        w.put(clk=0)
        w.wait(10)

    def ask(ap, read, addr, word, ack=1):
        a = low(addr >> 2, 2)
        for b in [1, ap, read, *a, (ap + read + sum(a)) & 1, 0, 1]:
            host(b)
        w.put(dio=1)
        bits = low(ack, 3)
        if read:
            bits += low(word, 32) + [bin(word).count("1") & 1]
            for b in bits:
                target(b)
            target(1)       # line is let go, then a clock passes with no owner
            target(1)
        else:
            for b in bits:
                target(b)
            target(1)
            target(1)
            for b in low(word, 32) + [bin(word).count("1") & 1]:
                host(b)
        for _ in range(r.randrange(0, 9)):
            host(0)
    w.wait(3000)
    for b in [1] * r.randrange(50, 60):
        host(b)
    if switch:
        for b in low(0xE79E, 16) + [1] * r.randrange(50, 60):
            host(b)
    for b in [0] * r.randrange(2, 12):
        host(b)
    said = [(0, 1, 0, idcode)]
    ask(*said[0])
    for i in range(more):
        w.wait(r.uniform(0, 2e4))
        q = [(0, 0, 0, 0x1E), (0, 0, 4, 0x50000000), (0, 1, 4, 0xF0000040), (1, 1, 0xC, 0),
             (0, 1, 0xC, 0x24770011)][i % 5]
        said.append(q)
        ask(*q)
    return w, said


def ps2(r, keys=(0x1C, 0xF0, 0x1C, 0x32, 0xF0, 0x32), period_us=80, gap_ms=(0.2, 0.9)):
    w = Wires(clk=1, data=1)
    p = period_us * 1000
    w.wait(20000)
    for k in keys:
        odd = 1 - (bin(k).count("1") & 1)
        for b in [0, *low(k, 8), odd, 1]:
            w.put(data=b)
            w.wait(p / 4)
            w.put(clk=0)
            w.wait(p / 2)
            w.put(clk=1)
            w.wait(p / 4)
        w.wait(r.uniform(*gap_ms) * 1e6)
    return w, list(keys)


def can(r, kbit=500, frames=None, gap_bits=(3, 60)):
    """one node hears another, so its answer bit is low"""
    w = Wires(rx=1)
    bit = 1e6 / kbit
    frames = frames or [(r.randrange(0x7F0), 0, [r.randrange(256) for _ in range(r.randrange(0, 9))]) for _ in range(5)]
    w.wait(20 * bit)
    for ident, ext, data in frames:
        if ext:
            bits = [0] + high(ident >> 18, 11) + [1, 1] + high(ident & 0x3FFFF, 18) + [0, 0, 0]
        else:
            bits = [0] + high(ident, 11) + [0, 0, 0]
        bits += high(len(data), 4) + [b for v in data for b in high(v, 8)]
        bits += crc(bits, 0x4599, 0, 15)
        out, run, last = [], 0, None
        for b in bits:
            out.append(b)
            run = run + 1 if b == last else 1
            last = b
            if run == 5:
                last = 1 - b
                out.append(last)
                run = 1
        for b in out + [1, 0, 1] + [1] * 7:
            w.put(rx=b)
            w.wait(bit)
        w.wait(bit * r.uniform(*gap_bits))
    return w, frames
