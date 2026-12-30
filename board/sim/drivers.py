# SPDX-License-Identifier: Apache-2.0
"""checks of two drivers of a Raspberry Pi 5, played beside models of these drivers written after their linux 6.12 sources

usage drivers.py, or drivers.play() from host.py
"""

import contextlib
import io
import os
import random
import re
import struct
import sys
import types
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import checks  # noqa: E402
import line  # noqa: E402


class Lights:
    """ws2812-pio, which also darkens all lights as it loads and 50 ms after a new brightness, then our ws2812_rx
    behind it, whose queue holds 16 words and which loses a rest of a picture while that is full"""

    def __init__(self, count):
        self.size, self.at, self.last = 4 * count, None, 0
        self.pixels, self.queue, self.stuck = bytes(self.size), [], []
        self.show()

    def write(self, now, data):
        if len(data) > 1:
            self.pixels, self.last = data.ljust(self.size, b"\0"), len(data)
        if self.at is None:
            self.at = now + 0.05 * (self.last < self.size)

    def due(self, now):
        if self.at is not None and now >= self.at:
            self.at = None
            self.show()

    def show(self):
        words = [v for i in range(0, self.size, 4) for v in (self.pixels[i + 1], self.pixels[i], self.pixels[i + 2])]
        for i, word in enumerate([*words, 0x8000 + len(words)]):
            if len(self.queue) == 16:
                self.stuck = [*words[i:i + 2], 0x8000 + i + len(words[i:i + 2])]
                return
            self.queue.append(word)

    def pull(self, n):
        out, self.queue = self.queue[:n], self.queue[n:] + (self.stuck if n else [])
        self.stuck = []
        return out


class Knob:
    """our encoder with an edge each ms, then rotary-encoder with four steps a period, whose reader has room for 128 events"""
    LEVELS = (1, 1), (0, 1), (0, 0), (1, 0)     # of uo0 and uo1 while a position rises

    def __init__(self, event, wires):
        self.event, self.wires, self.place, self.edges, self.events = event, wires, 0, [], []
        self.last = self.state()

    def state(self):
        a, b = (self.LEVELS[self.place % 4][w] for w in self.wires)
        return a << 1 | a ^ b

    def turn(self, now, steps):
        self.edges += [(now + 0.001 * i, 1 if steps > 0 else -1) for i in range(1, abs(steps) + 1)]

    def due(self, now):
        while self.edges and self.edges[0][0] <= now:
            self.place += self.edges.pop(0)[1]
            was, self.last = self.last, self.state()
            for e in ((2, 0, 1 if (was + 1) % 4 == self.last else -1), (0, 0, 0)):
                self.events.append(e)
                if len(self.events) == 128:
                    self.events = [(0, 3, 0), e]

    def read(self, n):
        n //= self.event.size
        out, self.events = self.events[:n], self.events[n:]
        return b"".join(self.event.pack(0, 0, *e) for e in out)


class Bridge(line.Bench):
    """our bridge, with a queue of our chip and no serial line"""

    def __init__(self, r):
        self.r, self.port, self.khz, self.shown = r, r.port, 60000, {}

    def pull(self, q, n=16):
        self.port.sleep(0.001)
        return self.r.part.pull(n)

    def push(self, q, words):
        self.r.part.turn(self.port.now(), words[0])

    def hear(self, wire, pin):
        pass

    def show(self, pin, wire):
        self.shown[pin] = int(wire[2:])


class Run:
    """what a check needs of a board with a Raspberry Pi 5"""
    real = True

    def __init__(self, seed, event):
        self.t, self.event, self.part, self.rnd, self.told = 0.0, event, None, random.Random(seed), []
        self.port = types.SimpleNamespace(now=lambda: self.t, sleep=self.sleep, gap=0.02)
        self.pi = types.SimpleNamespace(one=4, knob=(4, 3), lights="ws2812-pio gpio=4 num_leds=5", overlay=self.load)
        self.pi.free = self.pi.release = lambda: None
        self.pi.open_up = self.pi.remove = lambda _: None
        self.b = Bridge(self)

    def sleep(self, seconds):
        for _ in range(max(1, round(seconds * 1000))):
            self.t += 0.001
            if self.part:
                self.part.due(self.t)

    def load(self, words):
        if words.startswith("ws2812"):
            self.part = Lights(5)
        else:
            self.part = Knob(self.event, [self.b.shown[int(p)] for p in re.findall(r"pin_[ab]=(\d+)", words)])
        self.sleep(0.1)
        return 0, b""

    def tool(self, words, limit=20, root=False, data=None, **more):
        if words[0] == "dd":
            self.part.write(self.t, data)
        self.sleep(0.05)
        return 0, b""

    def select(self, files, *more):
        self.sleep(more[-1])
        return [f for f in files if self.part.events], [], []

    def files(self, pattern):
        return [pattern.replace("[0-9]", "0").replace("*", "0")]

    def bytes(self, n):
        return bytes(self.rnd.randrange(256) for _ in range(n))

    def log(self, *words):
        self.told.append(" ".join(map(str, words)))

    def of_pi(self, g):
        return g

    def fresh(self):
        pass

    def build(self, *_, **__):
        pass

    begin = build


def one(name, seed=1, event=struct.Struct("=qqHHi")):
    """an answer of one check, or what it raised, and its log"""
    r = Run(seed, event)
    f = next(f for n, *_, f in checks.CHECKS if n == name)
    here = mock.Mock(wraps=os, O_RDONLY=0, O_NONBLOCK=0, open=lambda *_: 9, close=lambda _: None, read=lambda _, n: r.part.read(n))
    with mock.patch.multiple(checks, create=True, os=here, EVENT=event, select=types.SimpleNamespace(select=r.select),
                             glob=types.SimpleNamespace(glob=r.files), open=lambda _: io.StringIO("rotary@3")), \
            mock.patch.object(checks.look, "tool", r.tool):
        try:
            return f(r), r.told
        except Exception as e:
            return f"{type(e).__name__} {e}", r.told


def play():
    for seed in range(20):
        got = one("linux-lights", seed)
        assert got[0] == "pictures 10 of 10", got
        for event in "=qqHHi", "=llHHi":        # of a computer with 64 and 32 bits
            got = one("linux-knob", seed, struct.Struct(event))
            assert got[0] == "turns 10 of 10", got
    print("lights and a knob of a raspberry pi 5 are right")


if __name__ == "__main__":
    with contextlib.suppress(BrokenPipeError):
        play()
