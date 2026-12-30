# SPDX-License-Identifier: Apache-2.0
"""stand-in for C code below MicroPython's module rp2, a state machine of world.cpp and a dma channel for it"""

import machine


class PIO:
    IN_LOW, IN_HIGH, OUT_LOW, OUT_HIGH = 0, 1, 2, 3
    SHIFT_LEFT, SHIFT_RIGHT = 0, 1
    JOIN_NONE, JOIN_TX, JOIN_RX = 0, 1, 2


class StateMachine:
    def __init__(self, id, program=None, **more):
        self.id, self.base, self.count = id, 0, 0
        machine.players.append(self)
        if program is not None:
            self.init(program, **more)

    def init(self, program, freq=-1, *, out_base=None, set_base=None, **more):
        if more or freq != -1 or set_base is not None:
            raise ValueError("this stand-in has out_base only")
        code, _, _, _, execctrl, shiftctrl, first, _, _ = program
        if len(code) > 32:
            raise OSError(12)
        first = (first,) if isinstance(first, int) else first
        if out_base.n >= 32:
            raise ValueError("out_base not within gpio_base range")
        self.base, self.count = out_base.n, len(first)
        rest = sum((v == PIO.OUT_HIGH) << i for i, v in enumerate(first))
        machine.tell("player", self.base, self.count, rest, execctrl >> 7 & 31, execctrl >> 12 & 31,
                     shiftctrl >> 19 & 1, shiftctrl >> 17 & 1, *[f"{w:x}" for w in code])

    def active(self, v=None):
        machine.tell("active", int(bool(v)))

    def release(self, n):
        if self.base <= n < self.base + self.count:
            machine.tell("free")
            self.count = 0


class DMA:
    def pack_ctrl(self, inc_write=True, treq_sel=63):
        return inc_write, treq_sel

    def config(self, read, write, count, ctrl, trigger=False):
        inc_write, request = ctrl
        if inc_write or request != (write.id >> 2 << 3) + (write.id & 3) or not trigger or count != len(read):
            raise ValueError("these settings do not feed this state machine")
        for i in range(0, count, 500):
            machine.tell("words", *[f"{w:x}" for w in read[i:i + 500]])

    def active(self, v=None):
        if v is None:
            return int(machine.ask("left")) > 0
        if not v:
            machine.tell("empty")
