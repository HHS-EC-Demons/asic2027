# SPDX-License-Identifier: Apache-2.0
"""our chip on Tiny Tapeout's demo board, driven by MicroPython on its RP2350"""

import binascii
import json
import time

import machine
import rp2
from machine import Pin
from ttboard.boot.demoboard_detect import DemoboardDetect
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode

NAME = "tt_um_hhs_asic2027"
SPEED = 500000          # bits a second on its host port, which takes up to an eighth of its clock
WIRES = ["uio" + str(i) for i in range(8)] + ["ui_in" + str(i) for i in range(8)]


@rp2.asm_pio(out_init=(rp2.PIO.OUT_HIGH,) * 4, out_shiftdir=rp2.PIO.SHIFT_RIGHT, autopull=True)
def play():
    out(pins, 4)                                                    # noqa: F821
    out(x, 28)                                                      # noqa: F821
    label("hold")                                                   # noqa: F821
    jmp(x_dec, "hold")                                              # noqa: F821


@rp2.asm_pio(out_init=rp2.PIO.OUT_HIGH, out_shiftdir=rp2.PIO.SHIFT_RIGHT, autopull=True)
def play_one():
    out(pins, 4)                                                    # noqa: F821
    out(x, 28)                                                      # noqa: F821
    label("hold")                                                   # noqa: F821
    jmp(x_dec, "hold")                                              # noqa: F821


class Chip:
    slots, mhz = 14, 60             # threads and clock
    alone = True                    # nothing but a demo board holds or joins its wires
    taken = ()                      # numbers in WIRES of wires which we never drive

    def __init__(self):
        tt = self.tt = self.board()
        self.ui, self.uo, self.io = [[getattr(tt.pins, port + str(i)).raw_pin for i in range(8)]
                                     for port in ("ui_in", "uo_out", "uio")]
        self.survey()
        self.cs = self.ui[5]
        self.cs.init(Pin.OUT, value=1)
        self.spi = machine.SoftSPI(baudrate=SPEED, polarity=0, phase=0,
                                   sck=self.ui[7], mosi=self.ui[6], miso=self.uo[7])
        self.player = rp2.StateMachine(4)       # first one of pio 1, whose request line is 8
        self.dma = rp2.DMA()
        self.programs = self.known()
        self.clock(self.mhz)

    def board(self):
        """our design is on, and pins of Tiny Tapeout's library may drive ui_in"""
        DemoboardDetect.probe()
        tt = DemoBoard.get()
        tt.mode = RPMode.ASIC_RP_CONTROL
        try:
            design = tt.shuttle.get(NAME)
        except AttributeError:                      # a list's name comes from a small memory, through uo_out
            raise RuntimeError("no " + NAME + " in this chip's list of designs, look for a stuck uo pin and for "
                               "a file of this chip in /shuttles")
        design.enable(force=True)                   # a new design may be listed as one of unknown danger
        return tt

    def known(self):
        with open("programs.json") as f:
            return json.load(f)

    def survey(self):
        """finds wires which a switch or another board holds, and wires joined there, while our chip rests"""
        self.tt.reset_project(True)
        wires, up = self.io + self.ui, [Pin.PULL_UP] * 16
        free = []
        for i, pin in enumerate(wires):
            kept = []
            for v in () if i in self.taken else (1, 0):
                pin.init(Pin.OUT, value=v)          # for a moment, then a pull keeps this level if nobody holds it
                pin.init(Pin.IN, Pin.PULL_UP if v else Pin.PULL_DOWN)
                kept.append(pin())
            pin.init(Pin.IN, Pin.PULL_UP)
            time.sleep_us(100)
            if not pin():                           # something else pulls it down
                up[i] = Pin.PULL_DOWN
                pin.init(Pin.IN, Pin.PULL_DOWN)
            if kept == [1, 0]:
                free.append(i)
        self.pulls, self.held = up, [WIRES[i] for i in range(16) if i not in free]
        self.joined = []                            # wires which move together, most often one alone
        for i in free:
            if any(i in some for some in self.joined):
                continue
            seen = []
            for v in (0, 1):
                wires[i].init(Pin.OUT, value=v)
                time.sleep_us(20)
                seen.append([j for j in free if wires[j]() == v])
            wires[i].init(Pin.IN, up[i])
            self.joined.append([j for j in seen[0] if j in seen[1]])
        if any([i] not in self.joined for i in (13, 14, 15)):
            raise RuntimeError((" and ".join(self.held) or "a wire of our host port") + " held or joined, but "
                               "our host port needs ui_in5 to ui_in7, turn off all switches and start again")
        for i in range(8, 13):
            if [i] in self.joined:
                wires[i].init(Pin.OUT, value=1)

    def clock(self, mhz):
        self.rest()
        self.tt.clock_project_PWM(mhz * 1000000)
        self.mhz, self.ratio = mhz, round(machine.freq() / mhz / 1e6)       # clocks of an RP2350 for one of ours
        self.reset()

    def rest(self):
        """stops all threads, since a reset or a new clock in mid write could change a word"""
        self.quiet()
        self.stop(0xFFFF)
        time.sleep_ms(1)

    def reset(self):
        """its memories keep all words"""
        self.rest()
        for pin in self.ui[:5]:
            pin(1)                  # one which we do not drive stays an input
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

    def stop(self, threads):
        """one bit for each"""
        self.frame(7, words=threads.to_bytes(2, "big"))

    # ---- waves for uio0 to uio3, or for one wire

    def wave(self, words, wire=None):
        """each word holds four levels in its low bits, and above these its clocks of an RP2350 less 3"""
        self.player.init(play if wire is None else play_one, out_base=self.io[wire or 0])
        self.player.active(1)
        self.dma.config(read=words, write=self.player, count=len(words),
                        ctrl=self.dma.pack_ctrl(inc_write=False, treq_sel=8), trigger=True)

    def playing(self):
        return self.dma.active()

    def quiet(self):
        """all eight wires are free, with a pull"""
        self.dma.active(0)
        self.player.active(0)
        for pin, pull in zip(self.io, self.pulls):
            pin.init(Pin.IN, pull)
