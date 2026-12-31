#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""strangers and exams for our player on an fpga board, and a judge of what our recorder heard there

usage tracks.py serve                       a line of json for each question of board/ears.py
      tracks.py paper seed count [part/parts]     how many languages our learner gets from such talks, without any chip
this process alone knows a true language, and our learner is another one which gets words of our tape and nothing else
"""

import json
import multiprocessing
import os
import random
import sys
from bisect import bisect_right

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "invented"), os.path.join(HERE, "..", "tools")]
import describe                                                     # noqa: E402
import run                                                          # noqa: E402
import talk                                                         # noqa: E402
from bits import CLK, Wrong, answer, encode, shapes, unit           # noqa: E402
from exam import BROKEN, GOOD, SILENT, Pair, hurt, plan             # noqa: E402
from lines import Limit                                             # noqa: E402
from ours import limits                                             # noqa: E402
from sheet import Mistake, Sheet                                    # noqa: E402

if "paper" in sys.argv:                 # only our bench has this file
    sys.path.append(os.path.join(HERE, "..", "board"))
    import ears                                                     # noqa: E402

EXCHANGES = 40          # as many as a slow line has in our simulation
CLOSE = 10              # exchanges which come after a pause of usual length, with fewer our learner can not know a shortest one
MORE = 20               # changes our host then hears of a next exchange
REEL = 3800             # changes of one part, since our player holds 4,096 entries and a long silence takes some
QUIET = 100000          # clocks of silence around a part, and twice a gap of this language if this is more
ENTRY = 1 << 20         # clocks one entry of our player lasts at most
EARLY = 8               # clock at which a wire of our player tells where a track begins
STRAY, LET, LATE = 0.1, 0.25, 1.01      # of a unit, of a bit, and clocks a level change may be off, first two as in invented/bench.cpp
QUEUE = 16              # words a queue of our chip holds
WORD = 1250             # clocks a word takes from our host to our chip
LONG = 1.2e6            # clocks of an exchange, from here on one run plays only two
SEEN = 3000             # level changes of one run, since our recorder holds 4,096


class Broken(Exception):
    """a fault of our own scripts or of a board"""


class Short(Wrong):
    """our recorder ended too early, or our chip never came that far"""


# ---- what our player gets ----
def rolled(spans, clocks):
    """entries of 3 bytes, clocks above four levels, from pairs of a clock and levels, until so many clocks are over"""
    out, times = [], [at for at, _ in spans[1:]] + [clocks]
    for (at, level), end in zip(spans, times):
        n = max(2, end - at)
        while n:
            part = n if n < ENTRY else min(n - 2, ENTRY - 1)        # an entry lasts 2 clocks at least
            out.append((part << 4 | level).to_bytes(3, "big"))
            n -= part
    return b"".join(out).hex()


def spread(spans):
    """same levels with 2 clocks between any two changes"""
    out = []
    for at, level in spans:
        out.append((max(at, out[-1][0] + 2) if out else at, level))
    return out
