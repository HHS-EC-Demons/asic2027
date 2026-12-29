# SPDX-License-Identifier: Apache-2.0
"""cases of our larger blind test for a board, each made from its seed alone, and what a board said about each

lottery.csv has a row for each case, with a short sum of all that goes to a board, answers of our simulation, and a sum of these
"""

import collections
import csv
import hashlib
import os
import pickle
import random
import signal

import cases
import readers

MOST = 4096                     # entries our player holds
FIRST = 13000                   # clocks of silence while our chip starts, then a case begins
PULL, SLOT = 15119, 3 * 601     # clocks until a first word is out, and from each to a next one
MORE = 6000                     # a case goes on for so many clocks after its name in simulation
TAIL = 78000                    # and words count for so many clocks after its last level
AFRESH = [140, 141, 142]        # data words which nine.s changes

Case = collections.namedtuple("Case", "row right order entries clocks sum")


def rows(text):
    return list(csv.DictReader(text.splitlines()))


def turns(rows, rnd):
    """waves in a random order with kinds in turns, each turn has as many cases of each kind"""
    waves = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in rows:
        waves[row["kind"]][row["seed"]].append(row)
    lists = [rnd.sample(list(w.values()), len(w)) for w in waves.values()]
    n = min(map(len, lists))
    return [[w for some in lists for w in some[len(some) * i // n:len(some) * (i + 1) // n]] for i in range(n)]


def in_order(answer):
    """wires of a case in order of pins, first two real ones and then two inside, as in check played"""
    clock, data, third = [answer.wires.get(role) for role in readers.Nine.roles[answer.kind]]
    first = [] if answer.kind == "ethernet" else [clock, third if answer.kind in ("spi", "i2c") else None, data]
    return list(dict.fromkeys(w for w in (*first, *(w for w in range(4) if w != data), data) if w is not None))


def packed(at, stop):
    """entries for our player with silence first, cut at a clock or where our player is full, and clocks of all"""
    times, levels = [0], [15]
    for clock, level in at:
        if clock >= stop or len(times) > MOST:
            break
        if level & 15 != levels[-1]:
            times.append(max(FIRST + clock, times[-1] + 2))     # an entry holds for 2 clocks at least
            levels.append(level & 15)
    times.append(max(FIRST + stop, times[-1] + 2))
    holds = [b - a for a, b in zip(times, times[1:])][:MOST]
    return b"".join((hold << 4 | level).to_bytes(3, "big") for hold, level in zip(holds, levels)), sum(holds)


def made(some):
    """all cases of one wave, a case with a name in simulation ends soon after"""
    kind, seed = {"ethernet": "eth"}.get(some[0]["kind"], some[0]["kind"]), int(some[0]["seed"])
    stops = [round(float(row["ms"]) * 60000) + MORE if row["ms"] else None for row in some]
    r = random.Random(f"{kind}{seed}flow")
    until = 1e9 if None in stops else 6e6 + max(stops) / 0.06
    wave, where, how, _ = cases.stream(kind, r, 40, seed % 2, until)
    right, state, out = cases.truth(kind, where, how), r.getstate(), []
    order = in_order(right[0])
    for row, stop in zip(some, stops):
        r.setstate(state)
        start = cases.begin(r, row["start"] != "rest")
        at, end, _ = cases.levels(wave, where, r, start, row["free"] == "noise", start + stop / 0.06 + 99 if stop else 1e9)
        entries, clocks = packed(at, min(end, stop or end))
        out.append(Case(row, right, order, entries, clocks, summed(bytes(order) + entries)))
    return out


def summed(data):
    return hashlib.sha256(data).hexdigest()[:6]


def prepared(waves, tasks=0):
    """cases of all these waves, each wave made by one of so many tasks beside this one, or by none"""
    if not tasks:
        yield from map(made, waves)
        return
    pipes, children = [], []
    try:
        for i in range(tasks):
            out, into = os.pipe()
            child = os.fork()
            if not child:
                make(waves[i::tasks], into)
            os.close(into)
            pipes.append(open(out, "rb"))
            children.append(child)
        for i in range(len(waves)):
            yield pickle.load(pipes[i % tasks])
    finally:
        for child in children:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        for pipe in pipes:
            pipe.close()


def make(waves, into):
    """a task of its own, which ends once nobody reads its pipe"""
    try:
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN)
        os.closerange(3, into)
        os.closerange(into + 1, 1024)
        os.nice(10)
        with open(into, "wb") as pipe:
            for some in waves:
                pickle.dump(made(some), pipe)
                pipe.flush()
    finally:
        os._exit(0)


# ---- what goes to our bridge for one case, and what comes back

def frame(*data):
    return b"S" + len(data).to_bytes(2, "big") + bytes(data)


def starts(prog):
    """frames after a reset of our chip, its program and all other words stay"""
    words = [b for at in AFRESH for b in prog.data[at].to_bytes(2, "big")]
    return frame(0x20, 0, AFRESH[0], *words) + frame(0xA0, 0, 2, 0x4C, 0xD1, 0, 0) + frame(0x60, 0, 0)


def words_of(case):
    """how many words our host pulls, of which most are empty"""
    return (case.clocks + TAIL - PULL) // SLOT + 2


def command(case, pins, begin, back):
    """all bytes for one case, after which our bridge needs no more of this serial line until its end

    back is how many recorded changes of a case before come first, so all bytes of this one arrive meanwhile
    """
    n = 1 + 3 * words_of(case)
    wires = b"".join(bytes([ord("W"), pin, 28 + wire, ord("I"), wire, pin]) for wire, pin in zip(case.order, pins))
    return (wires + b"P" + (len(case.entries) // 3).to_bytes(2, "big") + case.entries + b"ND" + back.to_bytes(2, "big")
            + b"AGX" + begin + b"S" + n.to_bytes(2, "big") + b"\x51" + bytes(n - 1))


def split(got, case, begin, back):
    """count and first changes of a case before, then words of this one with a place for each, or none if bytes are lost"""
    changes = 11 + 4 * back
    after = changes + 4 + len(begin) - 9
    letters = got[:9] + got[changes:changes + 4]
    if letters != b"WIWIWIWIPDAGX" or len(got) != after + 1 + 3 * words_of(case):
        return None
    told = got[after + 1:]
    return (int.from_bytes(got[9:11], "big"), got[11:changes],
            [(i // 3, told[i + 1] << 8 | told[i + 2]) for i in range(0, len(told), 3) if told[i] & 1])


def answer(case, words):
    """what these words say, as in lottery.csv"""
    said, _ = readers.Nine.read([w for _, w in words])
    ms = f"{(PULL + words[1][0] * SLOT - FIRST) / 60000:.3f}" if said else ""
    right = said and any(readers.same(t, said) for t in case.right)
    return {"input": case.sum, "verdict": "right" if right else "wrong" if said else "no name", "ms": ms,
            "answer": readers.told([said]) if said else "", "words": str(len(words)),
            "told": summed(b"".join(w.to_bytes(2, "big") for _, w in words))}
