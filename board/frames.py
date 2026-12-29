# SPDX-License-Identifier: Apache-2.0
"""levels of a drawn protocol as docs/describe.md has these, a port of our model in invented/, apart from our compiler"""


def turned(v, bits):
    return int(f"{v:0{bits}b}"[::-1], 2)


def check(c, words):
    """a check over pairs of a value and bits, with its highest power on top"""
    mask, r = (1 << c.bits) - 1, c.init
    for v, bits in words:
        if c.kind == "crc":
            for i in range(bits):
                top = r >> (c.bits - 1) & 1 ^ v >> (i if c.refin else bits - 1 - i) & 1
                r = (r << 1 ^ c.poly * top) & mask
        else:
            for at in range(0, bits, c.bits):
                part = v >> at & mask
                r = r + part & mask if c.kind == "sum" else r ^ part
    if c.refout:
        r = turned(r, c.bits)
    return ((-r if c.negate else r) ^ c.xor) & mask


def words(s, fields, values):
    """fields as pairs of a value and bits, with a check over those before"""
    out = []
    for f in fields:
        out += [(v if f.value is None else f.value, f.bits) for v in values[f.name]] if f.name else [(check(s.check, out), f.bits)]
    return out


def bits(s, frame):
    """in order of time, with parity and without stuffed ones"""
    out = []
    for v, n in frame:
        some = [v >> (i if s.low_first else n - 1 - i) & 1 for i in range(n)]
        out += some if s.parity is None else [*some, sum(some) + s.parity & 1]
    return out


def stuffed(s, some):
    if not s.stuff:
        return some
    out, run, last, (most, kind) = [], 0, None, s.stuff
    for b in some:
        run, last = run + 1 if b == last else 1, b
        out.append(b)
        if run == most and (kind == "equal" or b == (kind == "ones")):
            run, last = 1, 1 - b
            out.append(last)
    return out


def shapes(s, frame):
    """levels of a frame, each with units it lasts"""
    rest, out = int(s.rest), []
    if s.code == "uart":
        for v, n in frame:
            for at in range(0, n, s.char):
                c = v >> (at if s.low_first else n - s.char - at) & (1 << s.char) - 1
                out += [(1 - rest, 1), *((b if rest else 1 - b, 1) for b in bits(s, [(c, s.char)])), (rest, s.stop)]
        return out
    some = stuffed(s, bits(s, frame))
    if s.code == "pulse":
        if s.lead:
            out += [(1 - rest, s.lead[0]), (rest, s.lead[1])]
        for b in some:
            out += [(1 - rest, s.pulse[2 * b]), (rest, s.pulse[2 * b + 1])]
        return out + [(1 - rest, s.stop)] * (s.stop > 0)
    level = rest
    for b in s.lead + some:
        if s.code == "plain":
            pair = [b]
        elif s.code == "flip":
            pair = [level ^ (b == int(s.kind))]
        elif s.code == "manchester":
            pair = [b ^ (s.kind == "rise"), 1 - b ^ (s.kind == "rise")]
        else:
            pair = [1 - level, 1 - level ^ (b == int(s.kind))]
        out += [(int(v), 1) for v in pair]
        level = out[-1][0]
    return out


def moves(s, frame):
    """level changes from rest and back as units since a start and a level, and units a frame lasts"""
    out, at, level = [], 0, int(s.rest)
    for v, n in shapes(s, frame) + [(int(s.rest), 0)]:
        if v != level:
            out.append((at, v))
        at, level = at + n, v
    return out, at
