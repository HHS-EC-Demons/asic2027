# SPDX-License-Identifier: Apache-2.0
"""how a host reads answers of a naming program, one class for each program"""

import dataclasses


@dataclasses.dataclass
class Answer:
    kind: str
    wires: dict                 # pad of each role
    rate: int = 0
    turned: bool = False        # an inverted uart, or an spi which samples on a fall


def same(want, got):
    return (want.kind, want.wires, want.turned) == (got.kind, got.wires, got.turned) \
        and abs(want.rate - got.rate) <= .03 * want.rate


def told(words):
    """a list of answers in few letters"""
    return "/".join(a.kind + "".join(f" {k}{v}" for k, v in a.wires.items()) + (f" {a.rate}" if a.rate else "")
                    + (" turned" if a.turned else "") for a in words)


def others(a):
    return [b for b in range(4) if b != a]


class Identify:
    """programs/identify.s knows uart, spi and i2c"""

    program = "programs/identify.s"
    frames = []                 # sent before a start, command byte first
    rates = {"uart": [921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600]}
    kinds = ["uart", "spi", "i2c"]

    @staticmethod
    def read(words):
        """an answer, or none yet, and words of traffic after it"""
        if len(words) < 2:
            return None, []
        rnd, guess, *traffic = words
        if rnd == 0:
            scl = guess // 3
            return Answer("i2c", {"scl": scl, "sda": others(scl)[guess % 3]}), traffic
        if rnd < 5:
            cs, i = guess // 3, guess % 3
            clk, data = others(cs)[(i + 1) % 3], others(cs)[(i + (0 if rnd < 3 else 2)) % 3]
            return Answer("spi", {"cs": cs, "clk": clk, "data": data}, turned=not rnd % 2), traffic
        if rnd < 11:
            rate = Identify.rates["uart"][(rnd - 5) % 3 * 3 + (guess >> 2)]
            return Answer("uart", {"data": guess & 3}, rate, rnd >= 8), traffic
        return Answer(f"round {rnd}", {}), traffic


class Nine:
    """a program for all nine names, which tells a name, a word of wires, then traffic with bit 15 on first words"""

    program = "programs/nine.s"
    frames = [[0xA0, 2, 0x4CD1, 0]]     # crc 15 of can
    rates = {"uart": [1000000, 921600, 460800, 230400, 115200, 57600, 38400, 19200, 9600],
             "can": [500000, 250000, 125000, 100000, 83333]}
    rare = [500000, 250000, 31250, 4800, 2400, 1200]            # of a uart, since version two
    places = rates["uart"] + rates["can"] + [0, 0] + rare[2:]   # as an answer counts these
    kinds = ["uart", "spi", "i2c", "usb", "ethernet", "jtag", "swd", "ps2", "can"]
    # roles of clock, data and select, all as sigrok calls these
    roles = {"spi": ("clk", "data", "cs"), "i2c": (None, "sda", "scl"), "usb": ("dm", "dp", None), "uart": (None, "data", None),
             "ethernet": (None, "data", None), "jtag": ("tck", "tms", "tdo"), "swd": ("swclk", "swdio", None),
             "ps2": ("clk", "data", None), "can": (None, "data", None)}

    @staticmethod
    def read(words):
        if len(words) < 2:
            return None, []
        number, at, *traffic = words
        if not 1 <= number <= 9:
            return Answer(f"name {number}", {}), traffic
        kind = Nine.kinds[number - 1]
        if kind in ("uart", "can") and at & 31 >= len(Nine.places):
            return Answer(f"{kind} at no rate", {}), traffic
        fields = [at >> 10 & 31, at >> 5 & 31, at & 31]
        wires = {role: w - 20 for role, w in zip(Nine.roles[kind], fields) if role}
        if kind == "jtag":
            wires["tdi"] = 6 - sum(wires.values())
        rate = Nine.places[at & 31] if kind in ("uart", "can") else 0
        return Answer(kind, wires, rate, bool(at >> 15)), list(Nine.items(kind, traffic))

    @staticmethod
    def items(kind, traffic):
        """traffic in same words as judge.py"""
        if kind == "spi":
            return [w & 0xFF for w in traffic]
        if kind == "i2c":
            return [w >> 15 << 9 | w & 0x1FF for w in traffic]
        if kind == "swd":               # without its requests
            return [w for i, w in enumerate(traffic) if i % 3]
        if kind == "usb":
            return usb(traffic)
        return traffic


def usb(traffic):
    """packets without checksums"""
    packets, out = [], []
    for w in traffic:
        if w >> 15:
            packets.append([])
        if packets:
            packets[-1].append(w)
    for pid, *more in packets:
        out.append(pid)
        if pid & 3 == 1 and len(more) == 2:
            v = more[0] | more[1] << 8
            out += [f"frame {v & 2047}"] if pid & 255 == 0xA5 else [f"address {v & 127}", f"endpoint {v >> 7 & 15}"]
        elif pid & 3 == 3:
            out += more[:-2]
        else:
            out += more
    return out


READERS = {"identify": Identify, "nine": Nine}
