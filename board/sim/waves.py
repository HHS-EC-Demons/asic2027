# SPDX-License-Identifier: Apache-2.0
"""runs senders of test/test_nine.py without a simulator, and keeps levels of their four wires for a board to play

usage waves.py out.json, takes no simulator since a small clock stands in for cocotb
"""

import heapq
import itertools
import json
import os
import random
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PS = {"ps": 1, "ns": 10**3, "us": 10**6, "ms": 10**9}
CLOCK = 1e12 / 60e6         # ps, a board with half this clock plays at half speed
REST = 60                   # clocks before a first change
SEEDS = 4
MOST = 480                  # changes, since our chip keeps 511 until it has a name
MORE = 4000                 # of ethernet, where a first frame alone has more, and a board holds 4096


class Loop:
    """time which jumps from one event to a next"""

    def __init__(self):
        self.now, self.soon, self.count = 0, [], itertools.count()

    def at(self, ps, wake):
        heapq.heappush(self.soon, (self.now + ps, next(self.count), wake))

    def start(self, coro):
        def step():
            try:
                trigger = coro.send(None)
            except StopIteration:
                return
            trigger.arm(step)
        self.at(0, step)

    def run(self, done):
        while not done():
            self.now, _, wake = heapq.heappop(self.soon)
            wake()


loop = Loop()


# ---- as much of cocotb as our senders use

class Trigger:
    def __await__(self):
        yield self

    def arm(self, wake):
        """outputs of a chip never change here"""


class Timer(Trigger):
    def __init__(self, time, unit):
        self.ps = round(time * PS[unit])

    def arm(self, wake):
        loop.at(self.ps, wake)


class Event:
    def __init__(self):
        self.on, self.wakes = False, []

    def set(self):
        self.on = True
        for wake in self.wakes:
            loop.at(0, wake)
        self.wakes = []

    def clear(self):
        self.on = False

    def is_set(self):
        return self.on

    def wait(self):
        return Wait(self)


class Wait(Trigger):
    def __init__(self, event):
        self.event = event

    def arm(self, wake):
        if self.event.on:
            loop.at(0, wake)
        else:
            self.event.wakes.append(wake)


class First(Trigger):
    def __init__(self, *triggers):
        self.triggers = triggers

    def arm(self, wake):
        todo = [wake]

        def once():
            if todo:
                todo.pop()()
        for t in self.triggers:
            t.arm(once)


def same(*_, **__):
    """a decorator which leaves a test alone"""
    return lambda f: f


def get_sim_time(unit):
    return loop.now if unit == "ps" else loop.now / PS[unit]


def stand_in():
    """modules by names of cocotb"""
    start = types.SimpleNamespace(start_soon=lambda coro: loop.start(coro), test=same, parametrize=same)
    parts = {"cocotb": vars(start), "cocotb.triggers": dict(Timer=Timer, Event=Event, First=First, ClockCycles=None, RisingEdge=None),
             "cocotb.utils": dict(get_sim_time=get_sim_time), "cocotb.simtime": dict(get_sim_time=get_sim_time),
             "cocotb.clock": dict(Clock=None)}
    for name, has in parts.items():
        sys.modules[name] = types.ModuleType(name)
        vars(sys.modules[name]).update(has)
    sys.path[:0] = [os.path.join(HERE, "..", "..", d) for d in ("test", "tools")]
    import test_nine
    return test_nine


class Wires:
    """stands where a chip is in our tests, and keeps each change"""

    def __init__(self):
        self.uio, self.changes = 0xFF, []
        still = types.SimpleNamespace(value=0, value_change=Trigger())
        self.dut = types.SimpleNamespace(uio_out=still, uio_oe=still, uo_out=still)

    def set_uio(self, wire, v):
        if self.uio >> wire & 1 != v:
            self.uio ^= 1 << wire
            self.changes.append((loop.now, self.uio & 15))

    def uio_level(self, wire, pull=1):
        return pull


def played(idle, changes, phase):
    """entries of clocks to hold and levels, each of these holds for at least 2 clocks"""
    starts, before = [(0, idle)], None
    for t, lv in changes:
        due = REST + int((t - changes[0][0]) / CLOCK + phase)
        if due == before:           # two wires moved within one clock
            starts[-1] = starts[-1][0], lv
        else:
            starts.append((max(due, starts[-1][0] + 2), lv))
        before = due
    ends = [t for t, _ in starts[1:]] + [starts[-1][0] + 2]
    return [(end - t, lv) for (t, lv), end in zip(starts, ends)]


def wave(nine, kind, seed):
    """one sender with its own random wires, rate and words"""
    global loop
    loop = Loop()
    c, r = Wires(), random.Random(f"{kind} {seed}")
    w, said, marks, about = r.sample(range(4), 4), [], [], []
    most = MORE if kind == "ethernet" else MOST

    async def talk():
        dev = nine.TALKS[kind](c, r, w, said)
        about.extend(await dev.__anext__())
        await Timer(20, "us")
        about.append(c.uio & 15)
        c.changes = []
        while len(c.changes) < most:
            await dev.__anext__()
            marks.append((len(c.changes), len(said)))
        about.append("done")

    loop.start(talk())
    loop.run(lambda: "done" in about)
    _, clock, data, last, turned, idle, _ = about
    end, n = [m for m in marks if m[0] <= most or m == marks[0]][-1]
    changes, said = c.changes[:end], said[:n]
    if kind == "spi":               # nine.s tells words of one data wire
        words = {wire: [p[side] | nine.FIRST * (i == 0) for f in said for i, p in enumerate(f)]
                 for side, wire in enumerate(data)}
    else:
        words = {data: said}
    text = "".join(f"{hold << 4 | lv:06x}" for hold, lv in played(idle, changes, r.random()))
    return dict(kind=kind, seed=seed, clock=clock, last=last, turned=turned, idle=idle, words=words, play=text)


if __name__ == "__main__":
    found = stand_in()
    with open(sys.argv[1], "w") as f:
        json.dump([wave(found, kind, seed) for kind in found.TALKS for seed in range(SEEDS)], f)
