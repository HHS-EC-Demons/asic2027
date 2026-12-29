# SPDX-License-Identifier: Apache-2.0
"""our chip on Tiny Tapeout's demo board, driven by MicroPython on its RP2350"""

import binascii
import json
import time

import machine
import rp2
from ttboard.boot.demoboard_detect import DemoboardDetect
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode

NAME = "tt_um_hhs_asic2027"
SPEED = 500000          # bits a second on its host port, which takes up to an eighth of its clock


@rp2.asm_pio(out_init=(rp2.PIO.OUT_HIGH,) * 4, out_shiftdir=rp2.PIO.SHIFT_RIGHT, autopull=True)
def play():
    out(pins, 4)                                                    # noqa: F821
    out(x, 28)                                                      # noqa: F821
    label("hold")                                                   # noqa: F821
    jmp(x_dec, "hold")                                              # noqa: F821


class Chip:
    def __init__(self):
        DemoboardDetect.probe()
        tt = self.tt = DemoBoard.get()
        tt.mode = RPMode.ASIC_RP_CONTROL
        tt.shuttle.get(NAME).enable(force=True)     # a new design may be listed as one of unknown danger
        pins = {name: getattr(tt.pins, name) for name in
                [port + str(i) for port in ("ui_in", "uo_out", "uio") for i in range(8)]}
        held = [name for name in pins if name.startswith("ui_") and pins[name].mode != machine.Pin.OUT]
        if held:
            raise RuntimeError("a switch holds " + ", ".join(held) + " high, turn it off and start again")
        self.ui, self.uo, self.io = [[pins[port + str(i)].raw_pin for i in range(8)]
                                     for port in ("ui_in", "uo_out", "uio")]
        self.cs = self.ui[5]
        self.cs(1)
        self.spi = machine.SoftSPI(baudrate=SPEED, polarity=0, phase=0,
                                   sck=self.ui[7], mosi=self.ui[6], miso=self.uo[7])
        self.player = rp2.StateMachine(4)       # first one of pio 1, whose request line is 8
        self.dma = rp2.DMA()
        with open("programs.json") as f:
            self.programs = json.load(f)
        self.clock(60)

    def clock(self, mhz):
        self.tt.clock_project_PWM(mhz * 1000000)
        self.mhz = mhz
        self.reset()

    def reset(self):
        """its memories keep all words"""
        self.quiet()
        for pin in self.ui[:5]:
            pin(1)
