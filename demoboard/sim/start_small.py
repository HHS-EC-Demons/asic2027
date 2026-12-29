# SPDX-License-Identifier: Apache-2.0
"""runs small.py on a simulated board with an FPGA, after what Tiny Tapeout's own main.py does there"""

import sys

import machine
from ttboard.boot.demoboard_detect import DemoboardDetect
from ttboard.demoboard import DemoBoard

DemoboardDetect.probe()                 # this clears an FPGA, so our design comes after it
DemoBoard.get()
machine.Pin(1, machine.Pin.OUT, value=1)        # its loader leaves this reset high
machine.tell("load")
with open("small.py") as f:
    exec(f.read())
machine.ask("end")
sys.exit(0 if passed and not failed else 1)     # noqa: F821
