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
        mov p, {slice}
tick:   do 1 {{ p: }}
        mov y, stat
        bset y, 4, none                 # every guess was false
        dec z, tick
none:   cut
        ld p, [TRIES]
        sub p, 1
        st p, [TRIES]
        bne p, 0, again
        push 1, zero
        halt
found:  ld p, [my+15]                   # a frame is right
        bge p, 8, on
        dec p, later
        cut                             # and that is enough
        mov h, q
        ld z, [my+13]
        push 1, z
        st q, [my+13]
        mov p, 255                      # from now on this guess tells its words
        st p, [my+15]
        ld p, [z+PLACES-1]
        bclr p, 15, on
        guard off
        rewind {speed}
        jr p
later:  st p, [my+15]
on:     jr q
next:   ld p, [my+15]                   # a guess with a name looks for a next frame
        blt p, 8, go
wait:   mark uio0                       # and marks anew from time to time, since silence takes time to play
        rewind 2
        mode tape limit
        mov h, wait
        mov q, {silence}
        do 1 {{ now: ; edge: }}
        rewind {speed}
        ld h, [my+13]
go:     jr z
tell:   ld p, [my+15]                   # y goes to a host once a guess has a name
        blt p, 8, still
        push 1, y
still:  jr q
steps:  ld y, [my+14]                   # p bits enter a crc in x
bit:    bclr x, 0, zeros
        shr x, 1
        xor x, y
        dec p, bit
        jr q
zeros:  shr x, 1
        dec p, bit
        jr q
"""


def certain(s, fields):
    """bits of a frame which have to be right, those alike in each frame and those which change"""
    lead = 0
    if s.lead and s.code != "pulse":        # a regular start of a lead tells little
        step = 1 if s.code in ("plain", "manchester") else 0
        regular = next((i for i in range(1, len(s.lead)) if s.lead[i] != s.lead[i - 1] ^ step), len(s.lead))
        lead = min(regular - 1, 2) + len(s.lead) - regular
    alike, change = lead, 0
    for f in fields:
        times = s.words(f)[0] if f.times else 1
        if not f.name:
            change += f.bits
        elif f.value is not None:
            alike += f.bits
        if s.parity is not None:
            change += times * (f.bits // s.char if s.char else 1)
    return alike, change
