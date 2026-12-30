#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""writes a description of a protocol from a recording of two sides which talk

usage learn.py heard.txt
prints lines of docs/describe.md, or a line which starts with # and tells what stays open
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "tools")]
from clocked import Clocked, splits     # noqa: E402
import bits as wire                     # noqa: E402
import levels                           # noqa: E402
from ends import FLIP, Loose, lengths   # noqa: E402
from frame import CRCS, SUMS, TURNED, explain       # noqa: E402
from rule import Unknown, counted, number       # noqa: E402
from sheet import Mistake, Sheet        # noqa: E402
from tape import windows                # noqa: E402
from timed import Timed, characters, halves, pulses     # noqa: E402
from turns import again, chains, framed, numbers, shares        # noqa: E402
from wires import Roles                 # noqa: E402


def with_clock(roles):
    talk = Clocked(roles)
    best, why, tries = None, None, []
    for low in (False, True):
        try:
            tries += [(low, *x) for x in splits(talk, low)]
        except Unknown as e:
            why = why or e
    longer = []                         # last bits of a request may look like a line which waits
    for low, asks, says, after, ones in tries:
        for n in range(1, min(ones, 16) + 1):
            longer.append((low, [q + (q[-1] if len(roles.data) == 2 else "1") * n for q in asks], says, after - n, ones - n))
    for level, some in ((CRCS, tries), (SUMS, tries), (SUMS, longer), (TURNED, tries)):     # a crc is quick to find
        for low, asks, says, after, ones in some:
            try:
                found = explain(asks, says, low, 1, ones, True, level)
            except Unknown as e:
                why = why or e
                continue
            if some is longer and not found.sure:
                continue
            rank = *found.rank, 0 if says is None else -1 if after > 3 else 1
            if best is None or rank < best[0]:
                best = rank, found, after - found.moved
        if best and (best[1].sure or best[1].done):
            break
    if not best:
        raise why or Unknown("no request and answer fit")
    _, found, after = best
    ask = next(d for d in roles.data if len(roles.data) == 1 or d != talk.back)
    out = [names(roles, ask), f"code    clock {'first' if talk.early else 'second'}",
           f"rest    {'high' if talk.rest else 'low'}", *talk.numbers(after)]
    return out + [x.format(after=after) for x in found.lines()]


def names(roles, ask):
    out = ["data"] * roles.count
    if roles.clock is not None:
        out[roles.clock] = "clock"
    if roles.select is not None:
        out[roles.select] = "select"
    if len(roles.data) == 2:
        out[roles.data[ask == roles.data[0]]] = "back"
    return "wires   " + " ".join(out)


def readings(talk):
    """codes which suit all times, a text for each and one for its opposite, and frames"""
    got = list(pulses(talk))
    if not got:
        got = list(halves(talk))
    if not got:
        got = list(characters(talk))
    return got
