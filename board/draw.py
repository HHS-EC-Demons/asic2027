# SPDX-License-Identifier: Apache-2.0
"""draws recorded levels of raw logs with bytes decoded from them, usage draw.py out.svg log ..."""

import re
import sys
from html import escape

WIDE, LEFT, RIGHT, HIGH = 960, 150, 936, 22
TEXT, MUTED, GREEN, AMBER = "#e6f2ea", "#9dbcab", "#4fc79a", "#ffb43a"


def level(seen, t, bit=0):
    """level of one wire at time t"""
    now = seen[0][1]
    for at, v in seen:
        if at > t:
            break
        now = v
    return now >> bit & 1


def serial_bytes(seen, bit):
    """begin, end and value of each byte, sampled in the middle of each bit"""
    out, end = [], seen[0][0]
    for t, v in seen[1:]:
        if not v and t >= end:
            end = t + 9.5 * bit
            out.append((t, t + 10 * bit, sum(level(seen, t + (1.5 + k) * bit) << k for k in range(8))))
    return out


def spi_bytes(seen, sck, data):
    """begin, end and value of each byte, sampled as a clock rises"""
    rises = [t for (_, u), (t, v) in zip(seen, seen[1:]) if v & ~u & 1 << sck]
    out = []
    for i in range(0, len(rises) - 7, 8):
        part = rises[i:i + 8]
        out.append((part[0], part[7], int("".join(str(level(seen, t, data)) for t in part), 2)))
    return out


class Picture:
    def __init__(self, title):
        self.y, self.out = 34, []
        self.text(24, title, size=16)

    def text(self, x, words, fill=TEXT, size=14, end="start", y=None):
        self.out.append(f'<text x="{x:.1f}" y="{y or self.y}" font-size="{size}" fill="{fill}" text-anchor="{end}">'
                        f"{escape(words)}</text>")

    def line(self, x, y, path, more="", color=AMBER):
        self.out.append(f'<path d="M{x:.1f} {y}{path}" fill="none" stroke="{color}" stroke-width="2" {more}/>')

    def panel(self, title, begin, end):
        self.y += 42
        self.text(24, title, MUTED)
        self.y += 14
        self.begin, self.end = begin, end

    def x(self, t):
        return LEFT + (t - self.begin) * (RIGHT - LEFT) / (self.end - self.begin)

    def wire(self, name, seen, bit=0, color=TEXT):
        now, path = level(seen, self.begin, bit), ""
        top = self.y + HIGH * (1 - now)
        for t, v in seen:
            if self.begin < t < self.end and v >> bit & 1 != now:
                now ^= 1
                path += f"H{self.x(t):.1f}V{self.y + HIGH * (1 - now)}"
        self.line(LEFT, top, f"{path}H{RIGHT}", color=color)
        self.text(24, name, y=self.y + 16)
        self.y += HIGH + 14

    def told(self, found):
        """decoded bytes below their wire"""
        for t, end, v in found:
            self.line(self.x(t) + 2, self.y - 6, f"H{self.x(end) - 2:.1f}")
            self.text((self.x(t) + self.x(end)) / 2, v if isinstance(v, str) else f"{v:02x}", AMBER, end="middle", y=self.y + 11)
        self.y += 18

    def save(self):
        high = self.y + 14
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDE} {high}" width="{WIDE}" height="{high}" '
                "font-family=\"ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\">\n"
                f'<rect width="{WIDE}" height="{high}" rx="14" fill="#071a11"/>\n' + "\n".join(self.out) + "\n</svg>\n")


def pairs(words):
    """clock or time, then levels, over and over"""
    return [(float(t), int(v, 16)) for t, v in zip(words[::2], words[1::2])]


def draw(text):
    """svg of all recordings in raw logs, or nothing if there are none"""
    lines = re.findall(r"^ *[\d.]+ \[([\w-]+)\] (.*)$", text, re.M)

    def find(name, begin):
        return next((line[len(begin):].split() for n, line in lines if n == name and line.startswith(begin)), None)

    who, board = find("who", "clock khz "), find("start", "board ")
    if not who or not board:
        return ""
    khz, kind = int(who[0]), next(line for n, line in lines if n == "start")
    name = "acorn with two of our chips" if board[0] == "pair" else board[0]
    p = Picture(f"{name}, {kind}, chip at {khz / 1000:g} MHz, commit {who[4]}")
    empty = p.y

    def serial(title, seen, bit):
        got = serial_bytes(seen, bit)[:6]
        if got:
            p.panel(title, got[0][0] - 2 * bit, got[-1][1] + bit)
            p.wire("uo0", seen)
            p.told(got)

    words = find("edges", "edges serial clocks and level ")
    if words:
        serial("uart_tx at 921600 baud, by a recorder inside this FPGA, with bytes read from these levels",
               pairs(words), round(khz * 1000 / 921600))
    seen = pairs(find("edges", "edges spi clocks and levels ") or [])
    got = spi_bytes(seen, 3, 1)[:5]
    if got:
        gap = (got[0][1] - got[0][0]) / 7
        p.panel("spi_ctrl, by same recorder", got[0][0] - 2 * gap, got[-1][1] + gap)
        for name, bit in (("uio0 select", 0), ("uio3 clock", 3), ("uio1 data", 1)):
            p.wire(name, seen, bit)
        p.told(got)

    replies = []
    for name in ("flash_guess", "flash_plain"):
        seen = pairs(find("reply", f"reply {name} clocks and levels ") or [])
        edge = [end for _, end, _ in spi_bytes(seen, 3, 1)[:1]]
        seen = [(t - edge[0], v) for t, v in seen if edge]
        took = [t for t, v in seen if t > 0 and (v >> 2 & 1) != level(seen, 0, 2)]
        if took:
            replies.append((name, seen, took[0]))
    if len(replies) == 2:
        p.panel("answer to flash command 05, after its last clock edge", -26, 34)
        top = p.y
        p.wire("clock", replies[0][1], 3)
        for (name, seen, took), color in zip(replies, (GREEN, TEXT)):
            p.wire(name, seen, 2, color)
            p.text(p.x(took) + 8, f"{took:.0f} clocks, {took * 1e6 / khz:.0f} ns", AMBER, y=p.y - 20)
        p.line(p.x(0), top - 6, f"V{p.y}", 'stroke-dasharray="3 4"')

    words = find("capture", "capture serial us and level ")
    bit = [float(line.split()[-1]) for n, line in lines if n == "capture" and " bit us " in line]
    if words and bit:
        serial(f"uart_tx, by a Raspberry Pi on this wire, where a bit takes {bit[0]:.3f} us", pairs(words), bit[0])

    about, parts, words = (find("pair", f"shown {k} ") for k in ("protocol", "parts", "levels"))
    if words and "clock" in about:
        seen, bit, names = pairs(words), float(about[6]), about[8:]
        ck = names.index("clock")
        first = next(t for (t, v), (_, was) in zip(seen[1:], seen) if (v ^ was) >> ck & 1)
        frames = [(first + int(a) * bit, first + int(b) * bit, v) for a, b, v in zip(parts[::3], parts[1::3], parts[2::3])]
        p.panel(f"protocol {about[0]} of a public lottery, request of our first chip, answer of our second one, by a recorder inside this FPGA",
                first - bit, frames[-1][1] + bit)
        for i, wire in enumerate(names):
            p.wire(wire, seen, i)
        p.told(frames)
    return p.save() if p.y > empty else ""


def save(out, logs):
    """true if these logs had levels to draw"""
    text = ""
    for name in logs:
        with open(name) as f:
            text += f.read()
    picture = draw(text)
    if picture:
        with open(out, "w") as f:
            f.write(picture)
    return bool(picture)


if __name__ == "__main__":
    if not save(sys.argv[1], sys.argv[2:]):
        sys.exit("no recorded levels in these logs, run checks edges and reply first")
