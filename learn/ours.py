#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""what our compiler makes of a description"""

import describe
from lines import Limit
from sheet import Sheet

ROLES = "controller", "device"


class Maker(describe.Maker):
    """our compiler tries one place after another for an answer, and a last one counts"""
    turn = 0.5

    def __init__(self, sheet, role, turn, *more):
        Maker.turn = turn
        super().__init__(sheet, role, turn, *more)


describe.Maker = Maker


def limits(text):
    """what our compiler cannot do, nothing for a role it can write"""
    out = {}
    for role in ROLES:
        try:
            describe.write(text, role)
        except Limit as e:
            out[role] = str(e)
    return out


def answers(text):
    """bits after a request when our chip answers, nothing if it cannot"""
    try:
        describe.write(text, "device")
    except Limit:
        return None
    a, b = Sheet(text).after
    return a + Maker.turn * (b - a)
