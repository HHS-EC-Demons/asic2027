# SPDX-License-Identifier: Apache-2.0
"""cases of our blind tests, each a wave of one protocol from a seed, heard from rest or in mid traffic, by python alone"""

import math
import random

import readers
import traffic

BAUD, KBIT = [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600], [1000, 500, 250, 125, 100, 83.333]
GAPS = [(0, 0), (0, 2), (0, 30)]        # bits between bytes of a uart
ROLES = {"uart": {"tx": "data"}, "spi": {"cs": "cs", "sck": "clk"}, "i2c": {"scl": "scl", "sda": "sda"},
         "usb": {"dm": "dm", "dp": "dp"}, "eth": {"rd": "data"}, "jtag": {k: k for k in ("tdo", "tms", "tck", "tdi")},
         "swd": {"clk": "swclk", "dio": "swdio"}, "ps2": {"clk": "clk", "data": "data"}, "can": {"rx": "data"}}
AS = {"text": "uart", "pairs": "uart", "reads": "i2c"}      # more kinds, and which of our nine protocols each is
MORE, BYTES = ("text", "pairs"), 1500       # two more kinds of uart traffic, which may also fit upside down, and how much of these at least
LINES = ["{a:.2f},{b},{c}\n", "temp {a:.1f} C, load {b} percent, up {c} s\r\n", "[{c:08d}] sensor {b} is ready\r\n",
         '{{"id":{b},"level":{a:.2f}}}\n', "{c:08X} {b:02X} {b:04x}\r\n", "AT+CSQ\r\r\n+CSQ: {b},0\r\n\r\nOK\r\n"]


def plain(kind):
    """which of our nine protocols a kind of traffic is"""
    return AS.get(kind, kind)


def some(r, least, most):
    return [r.randrange(256) for _ in range(r.randrange(least, most))]


def letters(kind, r, how, n):
    """lines of text, or bytes whose bits at and at + 1 stay 0 and 1, where bit -1 is a start bit and bit 8 a stop bit"""
    if kind == "text":
        out = ""
        while len(out) < n:
            out += how["line"].format(a=r.uniform(-50, 50), b=r.randrange(100), c=r.getrandbits(24))
        return list(out[:n].encode())
    return [(v << 1 & ~(1 << how["at"] + 1) | 1 << how["at"] + 2) >> 1 & 255 for v in some(r, n, n + 1)]


def reads(r, to, register, again):
    """a master looks for devices, sets a register or reads one, and which of its messages begin without a stop before them"""
    value = lambda: r.choice([0, 255, r.randrange(16), r.randrange(256)])
    what = r.randrange(8)
    if what == 0:       # devices which exist answer
        return [[(at << 1, int(at != to))] for at in range(to - r.randrange(4), to + r.randrange(1, 4))], ()
    if what == 1:
        return [[(to << 1, 0), (register, 0)] + [(value(), 0) for _ in range(r.randrange(1, 3))]], ()
    n = r.randrange(1, 7)
    return [[(to << 1, 0), (register, 0)], [(to << 1 | 1, 0)] + [(value(), int(i == n - 1)) for i in range(n)]], (1,) * again


def settings(kind, r):
    """what stays alike in one wave"""
    how = {"rest": r.choice([3e4, 2e5, 1e6])}
    if plain(kind) == "uart":
        how |= {"baud": r.choice(BAUD), "flip": r.randrange(2), "gap": r.choice(GAPS)}
    if kind in MORE:
        how |= {"burst": r.choice([30, 300, 0]), "at": r.randrange(-1, 8), "line": r.choice(LINES)}
        if not how["burst"]:
            how |= {"rest": 0, "gap": r.choice(GAPS[:2])}
    elif kind == "spi":
        how |= {"half": r.choice([100, 250, 500, 1000, 5000]), "mode": r.randrange(4), "together": r.randrange(2)}
        how["together"] &= 1 - how["mode"] % 2      # a last edge which moves no data
    elif kind == "i2c":
        how |= {"khz": r.choice([50, 100, 400]), "to": r.sample([0xA0, 0x78, 0xD0, 0x91, 0x40, 0x3C], 2)}
    elif kind == "reads":
        how |= {"khz": r.choice([50, 100, 400]), "to": [r.randrange(8, 120)], "again": r.randrange(2), "register": r.choice([0, r.randrange(256)])}
    elif kind == "can":
        how |= {"kbit": r.choice(KBIT), "ids": [r.randrange(0x7F0) for _ in range(6)]}
    elif kind in ("jtag", "swd"):
        how |= {"half": r.choice([50, 125, 500, 2000]), "switch": r.randrange(2), "clock": r.randrange(2),
                "after": r.choice([0, 20])}
    elif kind == "eth":
        how |= {"jitter": r.choice([0, 1, 3, 5])}
    elif kind == "ps2":
        how |= {"period": r.uniform(60, 98)}
    elif kind == "usb":
        how["rest"] = 0
    return how


def piece(kind, r, how):
    """a wave, and what was sent in it"""
    if kind in MORE:
        return traffic.uart(r, how["baud"], how["flip"], letters(kind, r, how, how["burst"] or BYTES), how["gap"])
    if kind == "uart":
        return traffic.uart(r, how["baud"], how["flip"], some(r, 1, 40), how["gap"])
    if kind == "spi":
        frames = [[(r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 130 if how["long"] else 9))]
                  for _ in range(r.randrange(1, 7))]
        return traffic.spi(r, how["half"], how["mode"], frames, how["together"])[0], frames
    if kind == "i2c":
        sent = [[(r.choice(how["to"]), 0)] + [(b, 0) for b in some(r, *((6, 65) if how["long"] else (1, 6)))] for _ in range(r.randrange(1, 4))]
        return traffic.i2c(r, how["khz"], sent)
    if kind == "reads":
        return traffic.i2c(r, how["khz"], *reads(r, how["to"][0], how["register"], how["again"]))
    if kind == "can":
        wide = how["ids"][0] & 1        # half of all buses use ids of 29 bits
        sent = [(i * 0x42A5F & 0x1FFFFFFF if wide else i, wide, some(r, 0, 9))
                for i in (r.choice(how["ids"]) for _ in range(r.randrange(1, 4)))]
        return traffic.can(r, how["kbit"], sent)
    if kind == "jtag":
        ident = r.getrandbits(32) & ~0x80 | 1       # another device each time, so no lost id stays hidden
        return traffic.jtag(r, half=how["half"], idcode=ident, switch=how["switch"], scans=r.randrange(2, 5),
                            rest=how["clock"], after=how["after"])
    if kind == "swd":
        return traffic.swd(r, half=how["half"], switch=how["switch"], more=r.randrange(2, 20))
    if kind == "ps2":
        keys = [r.choice([0x1C, 0x32, 0x21, 0xF0, 0x23, 0x5A]) for _ in range(r.randrange(1, 4))]
        return traffic.ps2(r, keys=keys, period_us=how["period"], gap_ms=(0.2, 2))
    if kind == "usb":
        return traffic.usb(r, rest=0, count=9)
    frames = [[0xFF] * 6 + [2, 0, 0, 0, 0, r.randrange(256)] + [8, 6] + [r.randrange(256) for _ in range(46)]
              for _ in range(r.randrange(1, 4))]
    return traffic.eth(r, frames, jitter=how["jitter"])


def stream(kind, r, ms, long=0, until=math.inf):
    """one long wave of many pieces with rests between, its wires, what stays alike, and what each piece sent

    pieces which begin after until ns keep no levels, but all random numbers and times stay alike
    """
    where = dict(zip(traffic.KINDS[plain(kind)], r.sample(range(4), 4)))
    how = settings(kind, r) | {"long": long}
    if kind in MORE:
        ms = max(ms, BYTES * 1e4 / how["baud"])
    wave = traffic.Wires()
    wave.log, wave.t, parts = [], r.uniform(1e5, 9e5), []
    kept = traffic.Wires
    while wave.t < ms * 1e6:
        if wave.t > until:
            traffic.Wires = traffic.Length
        w, sent = piece(kind, r, how)
        if not wave.log:
            wave.log.append((0.0, w.log[0][1]))
        wave.log += [(wave.t + t, c) for t, c in w.log]
        parts.append((wave.t + w.t, sent))
        wave.t += w.t + how["rest"] * r.uniform(0.3, 1.7)
    traffic.Wires = kept
    return wave, where, how, parts


def spare(r, end):
    """levels of a wire nobody uses, at one level or with changes now and then"""
    how = r.choice(["low", "high", "slow", "once", "noise"])
    v = how != "low" and r.randrange(2) or int(how == "high")
    if how in ("low", "high"):
        return how, [(0.0, int(how == "high"))]
    out, t = [(0.0, v)], 0.0
    while t < end:
        t += r.uniform(0.3, 1.7) * {"slow": 2e5, "once": end, "noise": 3e4}[how]
        v ^= 1
        out.append((t, v))
    return how, out


def begin(r, late):
    """ns until a program starts, in mid traffic if late"""
    return r.uniform(0, 5e6) + 9e5 if late else 0


def levels(wave, where, r, start, noise, until=math.inf):
    """clocks and levels of uio0 to uio7 with a program starting at some time in ns, and what spare wires do"""
    events = [(t, where[name], v) for t, change in wave.log if t < until for name, v in change.items() if name in where]
    beside = []
    for i in range(4) if noise else ():
        if i not in where.values():
            how, changes = spare(r, wave.t)
            beside.append(f"uio{i} {how}")
            events += [(t, i, v) for t, v in changes if t < until]
    level, out = 0xFF, []
    for t, i, v in sorted(events, key=lambda e: e[0]):
        level = level & ~(1 << i) | v << i
        k = max(0, int((t - start) * 0.06))
        if out and out[-1][0] == k:
            out[-1] = (k, level)
        else:
            out.append((k, level))
    if out[0][0] > 0:
        out.insert(0, (0, 0xFF))
    return out, int((wave.t - start) * 0.06), beside


def truth(kind, where, how):
    """every answer which is right about a wave"""
    kind = plain(kind)
    wires = {role: where[name] for name, role in ROLES[kind].items()}
    name = {"eth": "ethernet"}.get(kind, kind)
    rate = how["baud"] if kind == "uart" else round(how["kbit"] * 1000) if kind == "can" else 0
    turned = bool(how["flip"]) if kind == "uart" else kind == "spi" and how["mode"] in (1, 2)
    data = [{"data": where[k]} for k in ("mosi", "miso")] if kind == "spi" else [{}]
    return [readers.Answer(name, wires | d, rate, turned) for d in data]


def case(kind, seed, late, noise, ms=40, long=0):
    """a wave, its end, every answer which is right about it, how it was made, and what each piece sent with its end"""
    r = random.Random(f"{kind}{seed}flow")
    wave, where, how, parts = stream(kind, r, ms, long)
    start = begin(r, late)
    at, end, beside = levels(wave, where, r, start, noise)
    shown = {k: v for k, v in how.items() if k not in ("to", "ids")}
    parts = [(int((t - start) * 0.06), sent) for t, sent in parts]
    return at, end, truth(kind, where, how), f"{shown} {' '.join(beside)}", parts
