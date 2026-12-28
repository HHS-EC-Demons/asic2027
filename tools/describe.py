#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""turns a short description of a wire protocol into a program for our chip

usage describe.py sheet.txt controller|device [-o program.s]
docs/describe.md tells what each line of a description means
"""

import sys
from math import ceil

import asm
from lines import KINDS, WINDOW, Limit, chunks
from sheet import Mistake, Sheet, flip, names_in

SPARE = 3                       # clocks a thread may lose to a host or another thread
MEMORY = range(288, 512)        # words free for a program, pages of slots nobody uses
TAPE = 480                      # changes our tape holds, less a few
HOST = 260                      # clocks a host takes for a word once a queue is full
ACTS = {"+": "add", "-": "sub", "^": "xor"}


class Run:
    """a check on its way through a frame, a plain number until a first value enters"""

    def __init__(self, check, cell):
        self.check, self.cell = check, cell
        self.known = check.start() if check else 0


class Maker:
    """collects lines of a program, and `path`, its steps in time"""

    def __init__(self, sheet, role, turn=0.5, boost=False):
        self.s, self.role, self.turn, self.boost = sheet, role, turn, boost
        self.lines, self.path, self.have, self.labels = [], [], {}, 0
        self.cells, self.top = {}, MEMORY.stop
        there = "back" if "back" in sheet.wires else "data"
        hear, talk = (there, "data") if role == "controller" else ("data", there)
        self.shared = bool(sheet.reply) and there == "data"
        self.code = KINDS[sheet.code](self, sheet, self.wired("tape", hear), self.wired("uio", talk))
        self.speed = self.code.speed()
        self.sent, self.todo = {}, []
        self.run = Run(sheet.check if any(not f.name for f in sheet.send) else None, "run")
        self.back = Run(sheet.check if any(not f.name for f in sheet.reply) else None, "back")
        self.pair = role == "device" and bool(self.run.check and self.back.check)

    # ---- lines ----
    def line(self, text, note=""):
        text = "        " + text
        self.lines.append(f"{text:<40}# {note}" if note else text)

    def op(self, *texts, note=""):
        for text in texts:
            self.line(text, note)
            self.path.append(("op",))

    def wait(self, ops, first):
        """so many instructions, then an event due so many clocks after one before"""
        self.path += [("op",)] * ops + ([("drive", first)] if first is not None else [])

    def hear(self, text, clocks, quiet=False, note=""):
        """a burst in tape time, which lasts so many clocks of a line"""
        self.line(text, note)
        self.path.append(("hear", clocks, quiet))

    def drive(self, text, first, note=""):
        """a burst in real time, due so many clocks after a last event, or None for any time"""
        self.line(text, note)
        self.path.append(("drive", first))
