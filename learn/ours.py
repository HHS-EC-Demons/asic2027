#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""what our compiler makes of a description"""

import os
from functools import lru_cache
from threading import Lock

import describe
import lines
from lines import Limit
from sheet import Sheet

ROLES = "controller", "device"


class Maker(describe.Maker):
    """our compiler tries one place after another for an answer, and a last one counts"""
    turn, rest, inside, tail = 0.5, None, 0, 0

    def __init__(self, sheet, role, turn, *more):
        Maker.turn = turn
        super().__init__(sheet, role, turn, *more)


describe.Maker = Maker
quiet, one = lines.Line.quiet, Lock()


def noted(self, bits, live=False):
    """our chip looks for so much silence before a frame, a frame holds less, and a last bit goes on after our chip took it"""
    Maker.rest, (Maker.inside, last), Maker.tail = bits, self.still(), self.tail / self.t
    if self.s.code == "pulse" and live:
        Maker.tail += last              # a last mark tells a bit, and its space is still to come
    return quiet(self, bits, live)


lines.Line.quiet = noted


def tries():
    """real pins give an edge one clock early or late, so learned lines get no tight program, unless a test sets TIGHT"""
    return describe.TRIES if os.environ.get("TIGHT") else (0,)


@lru_cache(4)
def made(text, role):
    """what our compiler cannot do, where in its window an answer comes, silence before a frame, most silence within and what a last bit goes on"""
    with one:
        Maker.turn, Maker.rest, Maker.inside, Maker.tail, stop = 0.5, None, 0, 0, ""
        try:
            describe.write(text, role, tries())
        except Limit as e:
            stop = str(e)
        return stop, Maker.turn, Maker.rest, Maker.inside, Maker.tail


def limits(text):
    """what our compiler cannot do, nothing for a role it can write"""
    return {role: made(text, role)[0] for role in ROLES if made(text, role)[0]}


def answers(text):
    """bits after a request when our chip answers, nothing if it cannot"""
    stop, turn, *_ = made(text, "device")
    a, b = Sheet(text).after
    return None if stop else a + turn * (b - a)


def rests(text, role="device"):
    """bits our chip rests before a frame, or nothing if it looks for no silence"""
    stop, _, rest, _, tail = made(text, role)
    s = Sheet(text)
    if stop or not rest:
        return None
    if role == "controller":
        return rest - tail
    if not s.reply:
        return rest - tail * (s.code == "uart")     # a last bit of other codes may end with one more change
    return rest + 0.5 * (s.code != "uart")          # a wire of ours is free half a bit later


def inside(text):
    """bits a frame may be silent, as far as our compiler knows"""
    return made(text, "device")[3]
