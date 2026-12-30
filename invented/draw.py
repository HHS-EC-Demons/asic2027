#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""draws wire protocols nobody has planned, knows nothing about our chip

usage draw.py seed first count, prints descriptions in words of docs/describe.md
"""

import copy
import hashlib
import math
import re
import sys

ROUND = (1, 1.2, 1.25, 1.5, 1.6, 2, 2.4, 2.5, 3, 3.2, 4, 4.8, 5, 6, 6.4, 7.5, 8, 9.6)
BAUD = (1200, 2400, 4800, 9600, 19200, 31250, 38400, 57600, 115200, 230400, 250000, 460800, 500000, 921600,
        1000000, 1500000, 2000000, 3000000)
POLYS = {4: (0x3, 0xF), 5: (0x05, 0x15, 0x09), 6: (0x03, 0x27, 0x2F), 7: (0x09, 0x65), 8: (0x07, 0x1D, 0x2F, 0x31, 0x9B, 0xD5),
         10: (0x233,), 11: (0x385,), 12: (0x80F,), 14: (0x0805,), 15: (0x4599,), 16: (0x1021, 0x8005, 0x3D65, 0xC867)}


class Dice:
    """random numbers from sha256, alike on every machine"""

    def __init__(self, seed):
        self.seed, self.n, self.pool = str(seed), 0, b""

    def below(self, n):
        if len(self.pool) < 8:
            self.pool += hashlib.sha256(f"{self.seed}/{self.n}".encode()).digest()
            self.n += 1
        v, self.pool = int.from_bytes(self.pool[:8], "big"), self.pool[8:]
        return v % n

    def pick(self, *of):
        return of[self.below(len(of))]

    def between(self, a, b):
        return a + self.below(b - a + 1)

    def chance(self, percent):
        return self.below(100) < percent

    def weigh(self, **of):
        k = self.below(sum(of.values()))
        for name, w in of.items():
            if k < w:
                return name
            k -= w


def rate(d, low, high):
    """on a log scale, mostly round numbers"""
    r = low * (high / low) ** (d.below(1 << 30) / (1 << 30))
    if d.chance(30):
        return int(float(f"{r:.2e}"))
    step = 10 ** math.floor(math.log10(r))
    return int(min((k * s for k in ROUND for s in (step, step * 10)), key=lambda v: abs(math.log(v / r))))


def field(d, bits, char, few, many):
    """size of a field, whole characters behind start bits"""
    if not char:
        return d.between(few, many)
    return char * d.between(1, max(1, min(many, 16) // char))


def draw(seed, number):
    """one protocol, drawn anew until it makes sense to anybody who builds it"""
    for again in range(1000):
        p = attempt(Dice(f"{seed}/{number}/{again}"))
        if p:
            return p
    raise RuntimeError("no protocol in 1000 draws")


def attempt(d):
    code = d.weigh(clock=30, uart=15, plain=12, flip=8, manchester=12, biphase=8, pulse=15)
    p = {"code": code, "rest": d.pick("high", "low"), "order": d.pick("low", "high"), "wires": ["data"]}
    two_way = d.chance(75)
    char = 0
    if two_way and d.chance(60 if code == "clock" else 35):
        p["wires"].append("back")
    if code == "clock":
        p["wires"].append("clock")
    if d.chance(70 if code == "clock" else 15):
        p["wires"].append("select")
        p["select"] = [d.pick("low", "low", "low", "high"), d.between(1, 4), d.between(1, 4)]
    p["wires"] = sorted(p["wires"], key=lambda w: d.below(1 << 20))

    # ---- one bit ----
    if code == "clock":
        p["kind"] = [d.pick("first", "second")]
        p["rate"] = rate(d, 1000, 4_000_000)
    elif code == "uart":
        char = int(d.weigh(**{"5": 5, "6": 5, "7": 15, "8": 60, "9": 15}))
        p["kind"] = [char, "stop", d.pick(1, 1, 2)]
        p["rate"] = d.pick(*BAUD) if d.chance(60) else rate(d, 1000, 4_000_000)
        p["rest"] = "high" if d.chance(85) else "low"
        p["order"] = "low" if d.chance(90) else "high"
    elif code == "pulse":
        a, b = d.between(1, 3), d.between(1, 4)
        if d.chance(50):                # a mark tells a bit
            c = a + d.between(1, 3)
            total = c + d.between(1, 3)
            e = total - a if d.chance(60) else b
            f = total - c if d.chance(60) else b
            shape = [a, e, c, f]
            stop = d.pick(0, 0, a)
        else:                           # a space tells a bit
            shape = [a, b, a, b + d.between(1, 3)]
            stop = d.between(1, 2)
        if d.chance(30):
            shape = shape[2:] + shape[:2]
        p["kind"] = shape + (["stop", stop] if stop else [])
        p["rate"] = rate(d, 1000, 4_000_000)
        if two_way or d.chance(70):
            p["lead"] = [d.between(4, 16), d.between(2, 8)]
    else:
        p["kind"] = {"plain": [], "flip": [d.pick(0, 1)], "manchester": [d.pick("rise", "fall")], "biphase": [d.pick(0, 1)]}[code]
        p["rate"] = rate(d, 1000, 4_000_000)
        p["lead"] = lead(d, p)
    if code in ("plain", "flip") and d.chance(70):
        p["stuff"] = [d.between(3, 7), "equal" if code == "plain" else "zeros" if p["kind"] == [1] else "ones"]
    if d.chance(35 if code == "uart" else 20):
        p["parity"] = d.pick("even", "odd")

    # ---- what a frame holds ----
    p["send"], p["reply"] = [], []
    checked = d.chance(75)
    if checked:
        p["check"] = check(d, p, char)
    head = []
    if d.chance(50):
        bits = field(d, 0, char, 3, 16)
        head.append(("to", bits, "", f"={d.below(1 << bits)}"))
    if d.chance(60):
        head.append(("op", field(d, 0, char, 1, 8), "", ""))
    if d.chance(20):
        head.append(("seq", field(d, 0, char, 2, 12), "", ""))
    size = d.weigh(count=55, fixed=30, none=15)
    reads = two_way and d.chance(50)
    if reads:
        head.append(("reg", field(d, 0, char, 3, 16), "", ""))
    if size == "count":
        bits = field(d, 0, char, 3, 8)
        low = d.pick(0, 1, 1, 1)
        high = min((1 << bits) - 1, d.between(2, 16))
        head.append(("count", bits, "", f"={low}..{max(high, low + 1)}"))
    head = sorted(head, key=lambda f: d.below(1 << 20))
    word = d.pick(8, 8, 8, 16, 16, 0, 0, 0, 0, 0) or d.between(3, 32)
    if char:
        word = char * d.between(1, 32 // char if char == 8 else 2)
    plus = d.pick("", "", "", "+1") if size == "count" else ""
    times = f"*count{plus}" if size == "count" else f"*{d.between(1, 8)}"
    if not reads and size != "none" or not head:
        if size == "none":
            size, times = "fixed", f"*{d.between(1, 8)}"
        head.append(("word", word, times, ""))
        echo = d.chance(40)
        if two_way and echo:
            how = d.pick("word", f"word^{d.below(1 << min(word, 16))}", f"word+{d.below(1 << word)}" if word <= 16 else "word")
            p["reply"].append(("word", word, times, "=" + how))
    elif reads:
        far = d.pick("", "", "+1")
        p["reply"].append(("word", word, times if size != "none" else "", f"=memory[reg{far}]"))
    p["send"] = head
    if two_way:
        extra = []
        for name, bits, _, value in head:
            if name in ("to", "op", "seq") and d.chance(50):
                how = d.pick(name, name, f"{name}^{d.below(1 << bits)}", f"{name}+1")
                extra.append((name, bits, "", "=" + how))
        if d.chance(40):
            bits = field(d, 0, char, 2, 8)
            extra.append(("status", bits, "", f"={d.below(1 << bits)}"))
        p["reply"] = extra + p["reply"]
        if not p["reply"]:
            bits = field(d, 0, char, 4, 8)
            p["reply"] = [("status", bits, "", f"={d.below(1 << bits)}")]
        p["after"] = turn(d, p)
    if checked:
        p["send"].append("check")
        if two_way and d.chance(90):
            p["reply"].append("check")
    return sane(d, p)


def lead(d, p):
    """bits before a frame, so a receiver finds a first bit and its place"""
    code, kind = p["code"], p["kind"]
    one = (p["rest"] == "low") if code == "plain" else kind[0] if code == "flip" else d.pick(0, 1)
    long = d.pick(0, 0, 4, 8, 16, 24)
    bits = [int(one) ^ (i & 1 if code in ("plain", "manchester") else 0) for i in range(long)] or [int(one)]
    word = d.pick(0, 1, 2, 4, 7, 8, 16)
    bits += [d.below(2) for _ in range(word)]
    if len(bits) > 1 and long and not word:
        bits[-1] ^= 1
    return "".join(map(str, bits))


def check(d, p, char):
    kind = d.weigh(crc=60, sum=25, xor=15)
    if kind == "crc":
        sizes = [n for n in range(4, 17) if not char or n % char == 0]
        bits = d.pick(*[n for n in sizes for _ in range(6 if n in (8, 16) else 1)])
        known = POLYS.get(bits, ())
        poly = d.pick(*known) if known and d.chance(60) else d.below(1 << bits) | 1
        full = (1 << bits) - 1
        low = (p["order"] == "low") != d.chance(10)
        return {"kind": kind, "bits": bits, "poly": poly, "init": d.pick(0, full, full, d.below(full)),
                "refin": low, "refout": low != d.chance(5), "xor": d.pick(0, 0, full, d.below(full))}
    bits = d.pick(char, char * 2 if char <= 8 else char) if char else d.pick(4, 8, 8, 8, 16, 16)
    full = (1 << bits) - 1
    return {"kind": kind, "bits": bits, "init": d.pick(0, 0, d.below(full)), "xor": d.pick(0, 0, full),
            "negate": kind == "sum" and d.chance(30)}


def turn(d, p):
    """bits until an answer, a clock makes that a whole number"""
    if p["code"] == "clock":
        return (d.pick(1, 1, 2, 4, 8, 16) if "back" not in p["wires"] else d.pick(0, 1, 2, 4, 8, 16),) * 2
    a = d.pick(1, 2, 2, 3, 4, 6, 8, 12, 16)
    return a, a + d.pick(2, 4, 4, 8, 8, 16, 32)


def length(p, fields):
    """most bits of one frame"""
    par = "parity" in p
    count = next((int(f[3].split("..")[1]) for f in p["send"] if f[0] == "count"), 0)
    total = 0
    for f in fields:
        if f == "check":
            total += p["check"]["bits"] + par
            continue
        times = f[2].lstrip("*")
        n = 1 if not times else count + times.count("+1") if times.startswith("count") else int(times)
        total += (f[1] + par) * n
    return total


def sane(d, p):
    """what a designer sees to, a clock error a receiver can stand and a pause it can tell from a frame"""
    longest = max(length(p, p["send"]), length(p, p["reply"]))
    if longest > 560 or longest < 8:
        return None
    none = any(f[0] == "count" and f[3].startswith("=0") for f in p["send"] if f != "check")
    if none and all(f != "check" and f[2] == "*count" for f in p["reply"]) and p["reply"]:
        return None         # an answer without a single bit
    code = p["code"]
    if code == "uart":
        run = p["kind"][0] + ("parity" in p) + 1 + p["kind"][2]
    elif code in ("plain", "flip"):
        run = p["stuff"][0] + 1 if "stuff" in p else longest
    elif code == "pulse":
        run = max(p["kind"][:4]) + max(p.get("lead", [0]))
    else:
        run = 2
    if code in ("plain", "flip") and "stuff" not in p and longest > 80:
        return None
    # two clocks, each off by this much, may move a sample by a quarter of a bit
    most = 25 / 2 / (run + 0.5)
    fits = [e for e in (0.1, 0.25, 0.5, 1, 1.5, 2, 3, 5) if e <= most and (code != "pulse" or e <= 3)]
    if not fits:
        return None
    p["error"] = d.pick(*fits[-4:])
    if code == "clock":
        p["gap"] = d.pick(2, 4, 8, 16) if "select" in p else d.pick(4, 8, 16, 32)
    elif "stuff" not in p and code in ("plain", "flip"):
        p["gap"] = d.pick(16, 24, 32, 48)
    else:
        p["gap"] = run + d.pick(2, 4, 8, 16, 32)
    return p


# ---- text ----
def items(fields):
    return " ".join(f if f == "check" else f"{f[0]}:{f[1]}{f[2]}{f[3]}" for f in fields)


def text(p):
    out = [("wires", " ".join(p["wires"])), ("code", " ".join(map(str, [p["code"], *p["kind"]]))),
           ("rate", f"{p['rate']} {p['error']}%"), ("rest", p["rest"]), ("order", p["order"])]
    if p.get("lead"):
        out.append(("lead", p["lead"] if isinstance(p["lead"], str) else " ".join(map(str, p["lead"]))))
    for k in ("parity", "stuff", "select"):
        if k in p:
            out.append((k, p[k] if isinstance(p[k], str) else " ".join(map(str, p[k]))))
    out.append(("send", items(p["send"])))
    if p["reply"]:
        a, b = p["after"]
        out.append(("reply", f"after {a if a == b else f'{a}..{b}'} {items(p['reply'])}"))
    if "check" in p:
        c = p["check"]
        t = f"{c['kind']} {c['bits']}"
        t += f" poly {c['poly']:#x}" if "poly" in c else ""
        t += "".join(f" {k} {c[k]:#x}" for k in ("init", "xor") if c[k])
        out.append(("check", t + "".join(f" {k}" for k in ("refin", "refout", "negate") if c.get(k))))
    out.append(("gap", str(p["gap"])))
    return "".join(f"{k:<8}{v}\n" for k, v in out)


# ---- one planted mistake ----
def constant(p, f):
    """value of a field which is one in every frame, also in an answer made from a constant, or None"""
    m = re.fullmatch(r"=(\w+)(?:([+^])(\d+))?", f[3])
    if not m:
        return None
    if m[1].isdigit():
        return int(m[1])
    v = next((constant(p, g) for g in p["send"] if g != "check" and g[0] == m[1]), None)
    if v is None or not m[2]:
        return v
    return (v + int(m[3]) if m[2] == "+" else v ^ int(m[3])) % (1 << f[1])


def twin(p, f):
    """whether a constant stays alike if its bits turn around"""
    v = constant(p, f)
    bits = "01" if v is None else f"{v:0{f[1]}b}"
    return bits == bits[::-1]


def rests(p, side):
    """whether each bit of a side stays on a wire's level at rest, so nobody sees which clock edge it goes with"""
    level = "1" if p["rest"] == "high" else "0"
    return p["code"] == "clock" and all(
        f == "check" or constant(p, f) is not None and set(f"{constant(p, f):0{f[1]}b}") == {level} for f in p[side])


def spoil(p, role, d):
    """a copy with one wrong detail in what a model sends, returns its name too"""
    q = copy.deepcopy(p)
    side = "send" if role == "device" or not p["reply"] else "reply"
    code = p["code"]
    # a constant such as 1001 reads alike from both ends, and so does a single bit
    ways = ["order"] if any(f != "check" and f[1] > 1 and not twin(p, f) for f in p[side]) else []
    if "check" in p[side]:
        ways += ["check"] * 3
    if any(f != "check" and constant(p, f) is not None for f in p[side]):
        ways += ["constant"] * 2
    if "parity" in p:
        ways += ["parity"]
    if code in ("uart", "plain", "flip"):
        ways += ["rate"]
    # a bit which stands from before a first edge until after a second one suits both
    suits = "second" if role == "device" else "first" if not p["reply"] else None
    if code not in ("uart", "plain") and p["kind"] != [suits] and not rests(p, side):
        ways += ["code"] * 2
    if len(p.get("lead", "")) > 1:
        ways += ["lead"]
    if "select" in p and role == "device":
        ways += ["select"]
    if p["reply"] and code != "clock":
        ways += ["after"]
    way = d.pick(*ways or ["order"])
    if way == "order":
        q["order"] = "low" if p["order"] == "high" else "high"
    elif way == "check":
        k = d.pick("init", "xor", "poly") if "poly" in p["check"] else "xor"
        q["check"][k] ^= 2 if k == "poly" else 1 << d.below(p["check"]["bits"])
    elif way == "constant":
        i = d.pick(*[i for i, f in enumerate(p[side]) if f != "check" and constant(p, f) is not None])
        f = p[side][i]
        q[side][i] = (*f[:3], f"={constant(p, f) ^ 1 << d.below(f[1])}")
    elif way == "parity":
        q["parity"] = "odd" if p["parity"] == "even" else "even"
    elif way == "rate":
        q["rate"] = int(p["rate"] * d.pick(0.8, 1.25))
    elif way == "code":
        k = p["kind"]
        swap = {"first": "second", "second": "first", "rise": "fall", "fall": "rise", 0: 1, 1: 0}
        if code == "pulse":
            q["kind"] = k[2:4] + k[:2] + k[4:]
        else:
            q["kind"] = [swap[k[0]]]
    elif way == "lead":
        if code == "pulse":
            q["lead"] = [p["lead"][0] * 2, p["lead"][1]]
        else:
            q["lead"] = p["lead"][:-1] + ("0" if p["lead"][-1] == "1" else "1")
    elif way == "select":
        q["select"][0] = "low" if p["select"][0] == "high" else "high"
    elif way == "after":
        a, b = p["after"]
        q["after"] = b + 4, b + 6
    return q, way


def main():
    if len(sys.argv) != 4:
        sys.exit("write draw.py seed first count")
    for i in range(int(sys.argv[2]), int(sys.argv[2]) + int(sys.argv[3])):
        print(f"# {i}\n{text(draw(sys.argv[1], i))}")


if __name__ == "__main__":
    main()
