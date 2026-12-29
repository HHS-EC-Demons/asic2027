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
        self.tt.reset_project(True)
        time.sleep_ms(1)
        self.tt.reset_project(False)
        time.sleep_ms(1)

    # ---- frames of its host port

    def frame(self, cmd, arg=0, addr=None, words=b"", read=0):
        """words are bytes, high half first, and each word read is None if it was not there"""
        out = bytes([cmd << 4 | arg]) + (b"" if addr is None else addr.to_bytes(2, "big")) + words
        back = bytearray(len(out) + 3 * read)
        self.cs(0)
        self.spi.write_readinto(out + bytes(3 * read), back)
        self.cs(1)
        return [back[i + 1] << 8 | back[i + 2] if back[i] == 1 else None for i in range(len(out), len(back), 3)]

    def write(self, addr, words):
        self.frame(2, addr=addr, words=b"".join(w.to_bytes(2, "big") for w in words))

    def read(self, addr, n):
        return self.frame(3, addr=addr, read=n)

    def push(self, q, words):
        self.frame(4, q, words=b"".join(w.to_bytes(2, "big") for w in words))

    def pull(self, q, n=1):
        return self.frame(5, q, read=n)

    def drain(self, q, n, ms):
        """n words of a queue, or fewer once so many ms are over"""
        out, end = [], time.ticks_add(time.ticks_ms(), ms)
        while len(out) < n:
            out += [w for w in self.pull(q, min(16, n - len(out))) if w is not None]
            if time.ticks_diff(end, time.ticks_ms()) < 0:
                break
        return out

    def status(self):
        """living threads, threads without rivals, late ones, queues, irq, version and tape"""
        return self.frame(8, read=7)

    def registers(self, thread, first, n):
        return self.frame(9, thread, addr=first, read=n)

    def load(self, name):
        prog = self.programs[name]
        self.frame(1, addr=0, words=binascii.unhexlify(prog["code"]))
        self.data(name)

    def data(self, name):
        """data words of a program, and a checksum rule if it has one"""
        for addr, words in self.programs[name]["data"]:
            self.write(addr, words)
        for words in self.programs[name].get("rules", ()):
            self.frame(10, addr=words[0], words=b"".join(w.to_bytes(2, "big") for w in words[1:]))

    def go(self, pc=0):
        self.frame(6, words=pc.to_bytes(2, "big"))

    # ---- waves for uio0 to uio3

    def wave(self, words):
        """each word holds four levels in its low bits, and above these twice its clocks less 3"""
        self.player.init(play, out_base=self.io[0])
        self.player.active(1)
        self.dma.config(read=words, write=self.player, count=len(words),
                        ctrl=self.dma.pack_ctrl(inc_write=False, treq_sel=8), trigger=True)

    def playing(self):
        return self.dma.active()

    def quiet(self):
        """all eight wires are free, with a pull up"""
        self.dma.active(0)
        self.player.active(0)
        for pin in self.io:
            pin.init(machine.Pin.IN, machine.Pin.PULL_UP)
