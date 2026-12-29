# SPDX-License-Identifier: Apache-2.0
"""stand-in for MicroPython's module machine, whose pins are those of world.cpp"""

_to = open("to_board", "w")
_back = open("from_board")
QUICK = 12              # our host port runs so many times faster than on a real board, near its limit


def tell(*what):
    _to.write(" ".join([str(w) for w in what]) + "\n")


def ask(*what):
    tell(*what)
    _to.flush()
    return _back.readline().strip()


class Bank:
    """registers for 48 pins, levels, drivers and pulls"""

    def __init__(self):
        self.out = self.oe = self.up = self.down = 0

    def set(self, **new):
        old = self.out, self.oe, self.up, self.down
        for name, v in new.items():
            setattr(self, name, v)
        now = self.out, self.oe, self.up, self.down
        if now != old:
            tell("pins", *[f"{v:x}" for v in now])

    def bit(self, name, n, v):
        return getattr(self, name) & ~(1 << n) | v << n


bank = Bank()


def levels():
    return int(ask("look"), 16)


class Memory:
    """registers of an RP2350 which Tiny Tapeout's library reads and writes for speed"""

    def place(self, at):
        """from 0xD0000010 on, a level or driver is written, set, cleared or turned, each for low and high pins"""
        i = (at - 0xD0000010) >> 2
        if not 0 <= i < 16:
            raise ValueError(f"no register {at:x} in this stand-in")
        return "out" if i < 8 else "oe", i >> 1 & 3, 32 * (i & 1)

    def __getitem__(self, at):
        if at in (0xD0000004, 0xD0000008):
            v, high = levels(), 32 * (at == 0xD0000008)
        else:
            name, _, high = self.place(at)
            v = getattr(bank, name)
        return v >> high & 0xFFFFFFFF

    def __setitem__(self, at, v):
        name, how, high = self.place(at)
        old, v, half = getattr(bank, name), v << high, 0xFFFFFFFF << high
        bank.set(**{name: [old & ~half | v, old | v, old & ~v, old ^ v][how] & (1 << 48) - 1})


mem32 = Memory()


class Pin:
    IN, OUT, OPEN_DRAIN, ALT = 0, 1, 2, 3
