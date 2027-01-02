#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""linux takes an old ps/2 keyboard for a usb keyboard, since our simulated chip stands between both

sudo modprobe vhci-hcd && sudo python3 partners/old_keyboard.py "An old keyboard says hello to Linux."
Our script plays a host controller for linux as usb_keys.py does, and a model of a keyboard on clock and data.
No host of our chip takes part once its programs have started.
"""

import os
import random
import re
import select
import struct
import sys

from piped import CLOCK, Chip
from usb_keys import Host, Linux, found

from keyboard import NAMES, Keyboard        # of test/
from ps2 import CLK, DATA, odd

STEP = 300                              # clocks, 5 us, and a keyboard looks at its wires once in each
HALF = 8                                # steps, so its clock runs at 12.5 kHz
CODES = "/usr/include/linux/input-event-codes.h"
OTHER = {"`": "GRAVE", "-": "MINUS", "=": "EQUAL", "[": "LEFTBRACE", "]": "RIGHTBRACE", "\\": "BACKSLASH", ";": "SEMICOLON", "'": "APOSTROPHE",
         ",": "COMMA", ".": "DOT", "/": "SLASH", "<": "102ND", "caps": "CAPSLOCK", "num": "NUMLOCK", "scroll": "SCROLLLOCK", "print": "SYSRQ",
         "menu": "COMPOSE", "kp/": "KPSLASH", "kp*": "KPASTERISK", "kp-": "KPMINUS", "kp+": "KPPLUS", "kp.": "KPDOT",
         "ctrl": "LEFTCTRL", "shift": "LEFTSHIFT", "alt": "LEFTALT", "gui": "LEFTMETA",
         "right-ctrl": "RIGHTCTRL", "right-shift": "RIGHTSHIFT", "right-alt": "RIGHTALT", "right-gui": "RIGHTMETA"}
SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))


class Desk(Chip):
    """our chip with a keyboard on uio2 and uio3, while a usb host plays uio0 and uio1"""

    def __init__(self):
        self.keys, self.low, self.left = Keyboard(None, 0, random.Random(1)), 0, STEP
        self.life = self.lives()
        super().__init__()

    def run(self, spans):
        batch = []
        for clocks, ui, uio, held in spans:
            while clocks:
                n = min(clocks, self.left)
                batch.append((n, ui, uio & 3 | 0xFC & ~self.low, held | self.low))
                clocks, self.left = clocks - n, self.left - n
                if not self.left:
                    super().run(batch)
                    next(self.life)
                    batch, self.left = [], STEP
        super().run(batch)

    def high(self, wire):
        _, _, out, oe = self.log[-1]
        return not (self.low | oe & ~out) >> wire & 1

    # ---- a keyboard, where each yield is a step
    def rest(self, n):
        for _ in range(n):
            yield

    def lives(self):
        k, quiet = self.keys, 0
        while True:
            yield
            quiet += 1
            if not self.high(CLK):                      # a host holds us off
                quiet = 0
            elif not self.high(DATA):                   # and wants to speak
                yield from self.hear()
                quiet = 0
            elif quiet > HALF + 2 and (k.answers or k.codes and not k.waits):
                yield from self.say(k.answers or k.codes)
                quiet = 0

    def say(self, where):
        bits = where[0] << 1 | odd(where[0]) << 9 | 1 << 10
        for i in range(11):
            yield from self.rest(HALF - 2)
            if not self.high(CLK):
                self.low = 0
                return
            self.low = (not bits >> i & 1) << DATA
            yield from self.rest(2)
            self.low |= 1 << CLK
            yield from self.rest(HALF)
            self.low &= ~(1 << CLK)
        self.low = 0
        self.keys.last = where.pop(0)

    def hear(self):
        v = 0
        for i in range(11):
            yield from self.rest(HALF - 2)
            self.low = (i == 10) << DATA                # a last bit is an answer of ours
            yield from self.rest(2)
            self.low |= 1 << CLK
            yield from self.rest(HALF)
            self.low &= ~(1 << CLK)
            yield
            v |= self.high(DATA) << i
        self.low = 0
        self.keys.took(v & 0x3FF)


def main(text):
    desk = Desk()
    linux = Linux(Host(desk, "keyboard"))
    events, k = found(linux), desk.keys
    with open(CODES) as f:
        numbers = {name: int(v) for name, v in re.findall(r"#define KEY_(\w+)\s+(\d+)\s", f.read())}
    codes = {numbers[OTHER.get(n) or re.sub("^kp", "KP", n).upper()]: n for n in NAMES}
    assert len(codes) == len(NAMES)
    seen = []

    def step(n):
        for _ in range(n):
            linux.step()
            while select.select([events], [], [], 0)[0]:
                for _, _, kind, code, value in struct.iter_unpack("qqHHi", os.read(events, 24 * 64)):
                    if kind == 1 and value < 2:         # 2 is a repeat which linux makes by itself
                        seen.append((codes.get(code, code), value))

    def rest():
        """until each code has gone through"""
        while k.codes or k.answers or k.waits:
            step(1)
        step(4)

    def tap(key):
        k.press(key)
        if key != "pause":
            k.release(key)
        rest()

    k.restart()
    rest()
    for letter in text:
        key = SHIFTED.get(letter, "space" if letter == " " else letter.lower())
        if key != letter and letter != " ":
            k.press("shift")
        tap(key)
        if "shift" in k.up:
            k.release("shift")
            rest()
    typed, shift = "", False
    for name, down in seen:
        if name == "shift":
            shift = down
        elif down:
            big = {v: u for u, v in SHIFTED.items()}
            typed += " " if name == "space" else big.get(name, name.upper()) if shift else name
    print(f"an old keyboard typed {text!r}, linux got {typed!r}")

    seen.clear()
    for key in NAMES:
        tap(key)
    n, wrong = len(seen), [(want, got) for want, got in zip([(name, v) for name in NAMES for v in (1, 0)], seen) if want != got]
    print(f"linux calls {len(NAMES)} keys by their right names, as {CODES} has them" if not wrong and n == 2 * len(NAMES) else
          f"{n} changes of keys, wrong {wrong[:5]}")
    step(40)
    light = [k.lights]                  # a light for each lock key, which linux turns on by itself
    for key in "caps", "num", "scroll":
        tap(key)                        # and off again, so nothing stays locked behind us
    step(40)
    light.append(k.lights)
    print(f"linux turned three lights on and then off, our keyboard got {light}, late {desk.late()}, wires driven apart {desk.clashes}")
    print(f"{desk.now * CLOCK / 1e9:.0f} ms of our chip")
    return typed != text or bool(wrong) or n != 2 * len(NAMES) or light != [7, 0] or desk.late() or desk.clashes


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
