# SPDX-License-Identifier: Apache-2.0
"""words programs/nine.s has to tell about made traffic, and whether a play told all of these"""
import traffic

FIRST = 0x8000      # bit 15 marks a first word of each message


def rows(parts):
    return [w | (0 if i else FIRST) for part in parts for i, w in enumerate(part)]


def usb(said):
    """each packet as its name and whole bytes, checksums too"""
    out = []
    for i, (name, *more) in enumerate(said):
        if name == "data":
            bits = [b for v in more[0] for b in traffic.low(v, 8)]
            pid = 0x3 if said[i - 1][0] == "setup" else 0xB
            bits += [1 - b for b in traffic.crc(bits, 0x8005, 0xFFFF, 16)]
        elif name == "ack":
            pid, bits = 0x2, []
        else:
            pid, bits = {"setup": 0xD, "in": 0x9}[name], traffic.low(more[0], 7) + traffic.low(more[1], 4)
            bits += [1 - b for b in traffic.crc(bits, 0x05, 0x1F, 5)]
        out.append([pid | (pid ^ 15) << 4] + [sum(b << i for i, b in enumerate(bits[at:at + 8])) for at in range(0, len(bits), 8)])
    return rows(out)


def swd(said):
    out = []
    for ap, read, addr, word in said:
        a = traffic.low(addr >> 2, 2)
        request = [ap, read, *a, (ap + read + sum(a)) & 1, 0, 1]
        out.append([int("".join(map(str, request)), 2), word & 0xFFFF, word >> 16])
    return rows(out)


def words(kind, said):
    """said is what a maker of traffic.py gives back, but whole frames of an spi bus, whose data wires differ"""
    if kind == "spi":
        return {"mosi": rows([a for a, _ in f] for f in said), "miso": rows([b for _, b in f] for f in said)}
    if kind == "i2c":
        return rows([b << 1 | ack for b, ack in m] for m in said)
    if kind == "can":
        return rows([(i >> 18 | 0x4000 if wide else i), *data] for i, wide, data in said)
    if kind == "eth":
        return [f[i] | f[i + 1] << 8 for f in said for i in range(0, 14, 2)]
    if kind == "jtag":      # an id is told once a tap reset comes before, so not on scans 2 and 4
        return [half for n, i in enumerate(said) if n % 2 or not n for half in (i & 0xFFFF, i >> 16)]
    return {"usb": usb, "swd": swd}.get(kind, list)(said)


def follow(told, sent, wrong=0):
    """wrong words told first, then where all others begin in sent at last, or none if these are no run of sent"""
    for skip in range(min(wrong, len(told)) + 1):
        part = told[skip:]
        for at in range(len(sent) - len(part), -1, -1):
            if sent[at:at + len(part)] == part:
                return skip, at
    return None
