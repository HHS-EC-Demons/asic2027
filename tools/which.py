#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""writes a program which names one of several protocols on unknown wires, then tells all words since a first edge

usage which.py one.txt two.txt ... [-o program.s]
docs/describe.md tells what each line of a description means
"""

import re
import sys
from functools import cached_property
from math import ceil

import asm
from describe import Maker
from lines import LONGEST, Limit, Line, chunks
from sheet import Mistake, Sheet, flip

SURE = 24               # bits which have to be right before a guess counts
MOST = 4                # frames a guess may take for that
TRIES = 3               # a first frame may be an answer or a broken one
HELD = 480              # changes of wires until a name, our tape holds 511 and time goes on
GUESSES = 13            # one more copy keeps time
OWN = 13                # words of memory for values of a guess

COMMON = """
# names one of {count} protocols on uio0 to uio3, then tells all words since a first edge
# queue 1 gets a number from 1, or 0 if none of these fits, then words of each frame
.equ TRIES 0
.equ PLACES 1           # where a guess starts, frames it needs above bit 8, bit 15 if tape holds these
.equ POLYS {polys}
.word TRIES {tries}
.word PLACES {places}
.word POLYS {values}
again:  mark uio0
        rewind 8
        mode tape limit
        mov y, {windows}                # wires rest so many windows between frames
        mov h, calm
        mov q, {window}
        do 1 {{ now: }}
        jal z, look
busy:   do 16 {{ edge: }}                 # a copy whose wire rests ends, a last one goes on
        jmp busy
more:   do 1 {{ now: ; edge: }}
        jmp again
calm:   dec y, more
start:  mark uio0                       # all wires rest
        mov h, start
        do 1 {{ now: }}
        jal z, look
        do 1 {{ edge: }}                  # a first wire moves
        cut
        rewind {speed}
        mode tape
        do 1 {{ now: }}
        fork {copies}
        add x, 1
        st x, [my+13]
        ld z, [my+13]
        ld y, [z+POLYS-1]
        st y, [my+14]
        ld p, [z+PLACES-1]
        shr q, p, 9
        and q, 7
        st q, [my+15]
        jr p
look:   fork 4                          # one copy looks at each wire
        add x, 20
        shl p, x, 5
        or pins, x, p
        jr z
keep:   mov z, {slices}                 # a copy which keeps time
