# SPDX-License-Identifier: Apache-2.0
"""runs each check once on a healthy chip and notes on tapes what our chip gets and which answers count

A hidden device and a drawing get a tape of their own, all others one for each check. For demoboard/grade.
"""

import json
import sys
import time

import chip
import first
import machine

# marks, a frame whose words all count or go on a list, ends of a list, words of a next frame which a check compares
# and words of a list whose low byte alone counts
EXACT, LISTED, BEGIN, END, LOOKS, LOW = range(6)
COMPARED = {"port": (0, 3, 5), "stops": (0, 1, 4)}      # words of a status, and other checks take its living threads alone
read_pin = machine.Pin.value


def value(pin, v=None):
    level = read_pin(pin, v)
    if v is None and pin.n >= 25:
        machine.tell("saw", pin.n)
    return level


class Chip(chip.Chip):
    listed, check = False, ""

    def frame(self, cmd, arg=0, addr=None, words=b"", read=0):
        if read:
            before = 1 + 2 * (addr is not None) + len(words)
            machine.tell("mark", LISTED if self.listed else EXACT, 8 * before, read)
        return super().frame(cmd, arg, addr, words, read)

    def status(self):
        """words which our check should not compare are missing, so a check which does stops here"""
        some = COMPARED.get(self.check, (0,))
        machine.tell("mark", LOOKS, 0, sum([1 << i for i in some]))
        return [w if i in some else None for i, w in enumerate(super().status())]

    def drain(self, q, n, ms):
        """goes on until its time is over, so a slower chip gets as long as from our script"""
        out, end = [], time.ticks_add(time.ticks_ms(), ms)
        if self.check.startswith("digits"):
            machine.tell("mark", LOW, 2, 40)            # bytes, beside what our chip notes of each
        machine.tell("mark", BEGIN, 0, n)
        self.listed = True
        while time.ticks_diff(end, time.ticks_ms()) >= 0:
            if len(out) >= n:
                time.sleep_us(200)
            out += [w for w in self.pull(q, min(16, n - len(out)) if len(out) < n else min(16, n)) if w is not None]
        self.listed = False
        machine.tell("mark", END, 0, 0)
        return out[:n]


def tapes(c):
    """name of each tape and what runs for it"""
    for one, _ in first.CHECKS:
        if one.__name__ not in ("names", "digits"):
            yield one.__name__, one
    with open("cases.json") as f:
        many = len(json.load(f))
    for i in range(many):
        yield f"names{i}", lambda c, log, i=i: first.names(c, log, i, i + 1)
    for i in range(len(c.programs["number"]["shown"])):
        yield f"digits{i}", lambda c, log, i=i: first.digits(c, log, i, i + 1)


def main():
    machine.Pin.value = value
    c, bad = Chip(), 0
    for name, one in tapes(c):
        if len(sys.argv) > 1 and not name.startswith(sys.argv[1]):
            continue
        said, c.check = [], name
        machine.tell("tape", name + ".tape")
        try:
            text = one(c, lambda *what: said.append(what))
        except first.Fail as e:
            text, bad = f"FAILED {e} {said}", bad + 1
        machine.tell("tape")
        print(name, text)
    machine.ask("end")
    return bad


sys.exit(main())
