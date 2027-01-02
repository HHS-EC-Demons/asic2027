# SPDX-License-Identifier: Apache-2.0
"""an old ps/2 keyboard with 105 keys, told by names, and what a usb keyboard says for each

Codes are scan code set 2 of ibm's 101 and 102 key keyboards with three more keys of a 105 key one, usages are page 7 of hid usage tables.
"""

from cocotb.triggers import First, Timer

from board import now
from ps2 import CLK, DATA, US, Lines, odd

ROWS = {
    "esc f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 f11 f12": "76 05 06 04 0c 03 0b 83 0a 01 09 78 07",
    "` 1 2 3 4 5 6 7 8 9 0 - = backspace": "0e 16 1e 26 25 2e 36 3d 3e 46 45 4e 55 66",
    "tab q w e r t y u i o p [ ] \\": "0d 15 1d 24 2d 2c 35 3c 43 44 4d 54 5b 5d",
    "caps a s d f g h j k l ; ' enter": "58 1c 1b 23 2b 34 33 3b 42 4b 4c 52 5a",
    "shift < z x c v b n m , . / right-shift": "12 61 1a 22 21 2a 32 31 3a 41 49 4a 59",
    "ctrl gui alt space right-alt right-gui menu right-ctrl": "14 e01f 11 29 e011 e027 e02f e014",
    "insert home pageup delete end pagedown up left down right": "e070 e06c e07d e071 e069 e07a e075 e06b e072 e074",
    "num kp/ kp* kp- kp7 kp8 kp9 kp+ kp4 kp5 kp6 kp1 kp2 kp3 kpenter kp0 kp.": "77 e04a 7c 7b 6c 75 7d 79 6b 73 74 69 72 7a e05a 70 71",
    "scroll": "7e",
}
SCAN = {k: list(bytes.fromhex(v)) for names, codes in ROWS.items() for k, v in zip(names.split(), codes.split(), strict=True)}
MIDDLE = "insert home pageup delete end pagedown up left down right".split()
MODS = "ctrl shift alt gui right-ctrl right-shift right-alt right-gui".split()          # bits 0 to 7
# usages from 4 on, in order, where # is a key of other layouts which has no code of its own
ORDER = [*"abcdefghijklmnopqrstuvwxyz1234567890", "enter", "esc", "backspace", "tab", "space", *"-=[]\\#;'`,./", "caps",
         *(f"f{i}" for i in range(1, 13)), "print", "scroll", "pause", "insert", "home", "pageup", "delete", "end", "pagedown",
         "right", "left", "down", "up", "num", "kp/", "kp*", "kp-", "kp+", "kpenter", *(f"kp{i}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 0)),
         "kp.", "<", "menu"]
NAMES = [k for k in ORDER if k != "#"] + MODS


class Keyboard(Lines):
    """makes every clock, keeps codes until a host lets them go, and says its last byte again if asked

    half is half a clock in us, 30 to 50 in a real one
    """

    def __init__(self, board, half, r):
        super().__init__(board, "keyboard")
        self.half, self.r = half * US, r
        self.codes, self.answers = [], []
        self.up = {}            # each key held down, and what it says as it goes up
        self.lights, self.waits = 0, False
        self.last, self.fell = None, 0
        self.wrong, self.spoilt = 0.0, 0        # how likely a byte goes out with wrong parity, and how many did
        self.gone = False                       # true while its plug is out
        # a byte stopped by a host comes again, unless clock 10 has begun by ibm's book, or clock 11 by a guide of adam chapweske,
        # who lets a keyboard go back to a first byte of this code too, such as e0
        self.sure, self.whole, self.begun = r.choice((10, 11)), r.random() < 0.5, []
        self.refuse = 0         # how many commands it asks for once more
        self.heard, self.log = [], False        # true prints each byte

    def note(self, text):
        if self.log:
            print(f"{now() / 1e6:10.1f} us {text}")

    # ---- keys ----
    def around(self, key):
        """codes before and after a key which keep shift and num lock away from it"""
        held = [s for s in ("shift", "right-shift") if s in self.up]
        off = held and (key == "kp/" or key in MIDDLE and not self.lights & 2)
        if off:
            return [v for s in held for v in [0xE0, 0xF0] + SCAN[s]], [v for s in held for v in [0xE0] + SCAN[s]]
        if key in MIDDLE and self.lights & 2 and not held:
            return [0xE0, 0x12], [0xE0, 0xF0, 0x12]
        return [], []

    def press(self, key):
        held = {k.split("-")[-1] for k in self.up}
        if key == "pause":              # all at once, and nothing as it goes up
            self.codes += bytes.fromhex("e07ee0f07e" if "ctrl" in held else "e11477e1f014f077")
            return
        make, (before, after) = SCAN.get(key), self.around(key)
        if key == "print":
            make = [0x84] if "alt" in held else [0xE0, 0x7C]
            if not held & {"alt", "ctrl", "shift"}:
                before, after = [0xE0, 0x12], [0xE0, 0xF0, 0x12]
        self.codes += before + make
        self.up[key] = make[:-1] + [0xF0, make[-1]] + after

    def release(self, key):
        self.codes += self.up.pop(key)

    def repeat(self, key):
        """says once more that a key is down, as a key held for long does"""
        up = self.up[key]
        at = up.index(0xF0)
        self.codes += up[:at] + [up[at + 1]]

    def restart(self):
        """as after power on, with no key down and all lights off"""
        self.codes, self.answers, self.up, self.begun = [0xAA], [], {}, []
        self.lights, self.waits, self.gone = 0, False, False

    def overrun(self):
        """says that it lost some codes, as if all its keys went up"""
        self.codes += [0]
        self.up = {}

    # ---- wires ----
    async def run(self):
        b, held = self.b, None
        while True:
            if self.gone:
                await self.part(1)
                held = None
            elif not b.level[CLK]:      # a host holds us off
                low = b.since[CLK]
                await b.rise(CLK)
                held = now() - low
            elif not b.level[DATA]:     # and wants to speak
                assert held is None or held >= 100 * US, "clock was not held low for 100 us"
                await self.hear()
                held = None
            elif (self.answers or self.codes and not self.waits) and now() - b.since[CLK] >= 1.25 * self.half:
                await self.say(self.answers or self.codes)
            else:
                await First(b.moved[CLK].wait(), self.part(0.25))

    def part(self, n):
        """this many halves of a clock"""
        return Timer(round(n * self.half), "ps")

    async def say(self, where):
        """a byte, which has to wait if a host stops it"""
        v, spoil = where[0], self.r.random() < self.wrong
        bits = v << 1 | (odd(v) ^ spoil) << 9 | 1 << 10
        for i in range(11):
            await self.part(0.75)
            if self.gone or not self.b.level[CLK] and i < self.sure:
                self.data(1)
                self.note(f"stops {v:02x} at clock {i + 1}")
                if self.whole and where is self.codes:
                    where[:0], self.begun = self.begun, []
                return
            self.data(bits >> i & 1)
            await self.part(0.25)
            self.clk(0)
            self.fell = now()
            await self.part(1)
            self.clk(1)
        self.data(1)
        self.note(f"sends {v:02x}{' with wrong parity' * spoil}")
        where.pop(0)
        if where is self.codes:
            self.begun = self.begun + [v] if v in (0xE0, 0xE1, 0xF0) else []
        self.last = v
        self.spoilt += spoil

    async def hear(self):
        v = 0
        for i in range(10):
            await self.part(1)
            if self.gone:
                return
            self.clk(0)
            await self.part(1)
            self.clk(1)
            await self.part(0.125)
            self.b.still(DATA, self.half / 8000)
            v |= self.b.level[DATA] << i
        await self.part(0.75)
        self.data(0)
        await self.part(0.25)
        self.clk(0)
        await self.part(1)
        self.clk(1)
        self.data(1)
        self.took(v)

    def took(self, v):
        """what it does with ten bits, a byte with its parity and stop"""
        assert v >> 9 == 1 and v >> 8 & 1 == odd(v & 255), f"bad stop or parity in {v:x}"
        v &= 255
        self.note(f"hears {v:02x}")
        self.heard.append(v)
        if v == 0xFE:
            self.answers.insert(0, self.last)
        elif self.refuse:
            self.refuse -= 1
            self.answers = [0xFE]
        elif v == 0xED:
            self.waits, self.answers = True, [0xFA]
        elif self.waits and v < 8:
            self.lights, self.waits, self.answers = v, False, [0xFA]
        else:
            self.answers = [0xFE]       # no command, as lights are to a keyboard which has just started again


class Reports:
    """what a usb keyboard has to say for keys which go down and up, each time something changes"""

    def __init__(self):
        self.mods, self.keys, self.want = 0, [], []

    def say(self):
        self.want.append([self.mods, 0] + ([1] * 6 if len(self.keys) > 6 else (self.keys + [0] * 6)[:6]))

    def press(self, key):
        if key in MODS:
            self.mods |= 1 << MODS.index(key)
        else:
            self.keys.append(4 + ORDER.index(key))
        self.say()
        if key == "pause":
            self.release(key)

    def release(self, key):
        if key in MODS:
            self.mods &= ~(1 << MODS.index(key))
        else:
            self.keys.remove(4 + ORDER.index(key))
        self.say()

    def restart(self):
        if self.mods or self.keys:
            self.mods, self.keys = 0, []
            self.say()
