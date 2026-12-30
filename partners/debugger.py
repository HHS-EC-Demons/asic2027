#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OpenOCD, a stock debugger, finds two of our simulated chips on one jtag chain and works with both

python3 partners/debugger.py
Its driver remote_bitbang sends a letter for each change of a pin, and this script only puts these levels on wires.
"""

import random
import re
import socket
import subprocess
import sys

from piped import Chip

TMS, TDI, TDO, TCK = range(4)                   # wires on uio
IDS = 0x4BA09477, 0x20275043                    # of a chip next to tdi of our debugger, and of one next to its tdo
DATA, BYPASS = 8, 15                            # instructions of jtag_tap


class Chain:
    def __init__(self):
        self.chips, self.tdo = [Chip(), Chip()], [1, 1]
        for chip, ident in zip(self.chips, IDS):
            chip.uio, chip.held = 1 << TMS | 1 << TDI, 1 << TMS | 1 << TDI | 1 << TCK
            chip.start("jtag_tap", ID_LOW=ident & 0xFFFF, ID_HIGH=ident >> 16)
            chip.wait(600)

    def put(self, tck, tms, tdi):
        """levels for 0.5 us, a first chip's tdo is a second chip's tdi"""
        for _ in range(2):
            for chip, data in zip(self.chips, (tdi, self.tdo[0])):
                chip.uio = tms << TMS | data << TDI | tck << TCK
                chip.wait(15)
                chip.since(chip.now)
            self.tdo = [out >> TDO & 1 if on >> TDO & 1 else 1 for _, _, out, on in (chip.log[-1] for chip in self.chips)]

    def letter(self, c):
        """gives a level for R, which asks for tdo"""
        if c in "01234567":
            self.put(int(c) >> 2, int(c) >> 1 & 1, int(c) & 1)
        return self.tdo[1] if c == "R" else None
