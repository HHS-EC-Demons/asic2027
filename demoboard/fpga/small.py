# SPDX-License-Identifier: Apache-2.0
"""our checks for a copy of our chip with 2 of its 14 threads, in the FPGA Tiny Tapeout sells in place of a chip

Its design has to be loaded before. Nothing here writes a file or touches a pin which loads an FPGA.
python3 demoboard/pack.py small puts all this into one file, for a board which other people use too.
"""

from chip import Chip
from first import DemoBoard, run


class Small(Chip):
    slots, mhz = 2, 12
    alone = False                       # a Raspberry Pi sits beside each board at fpgas.online
    taken = (0, 1, 2, 3, 8, 9, 10, 11)  # and its SPI driver holds uio0 to uio3 and ui0 to ui3

    def board(self):
        return DemoBoard.get()          # a probe of this board would clear its FPGA

    def known(self):
        return PROGRAMS                 # noqa: F821


def small():
    c = Small()
    print("held", c.held, "joined", [some for some in c.joined if len(some) > 1])
    ends = run(c, None, False, lambda *what: print("  ", *what))
    c.quiet()
    print(ends[0], "passed,", ends[1], "failed")
    return ends


passed, failed = small()
