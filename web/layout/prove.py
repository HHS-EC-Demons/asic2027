"""checks that transistors found in shapes of a cell compute what its library promises"""

import random

from shapes import settle

RAILS = {"VDD": 1, "VSS": 0}


def right(role, fets, logic):
    try:
        return same(role, fets, logic)
    except ValueError:
        return False


def same(role, fets, logic):
    pins, outs = logic["in"], logic["out"]
    if role == "gate":  # every mix of inputs
        for mix in range(1 << len(pins)):
            level = settle(fets, RAILS | {p: mix >> i & 1 for i, p in enumerate(pins)}, {})
            if any(level.get(p) != table >> mix & 1 for p, table in outs.items()):
                return False
        return True

    # one input at a time, in random order, beside a short model of a flip-flop or a clock gate
    clock, data = pins[:2]
    now, level, kept = dict.fromkeys(pins, 0), {}, 0
    roll = random.Random(1)
    for step in range(400):
        level = settle(fets, RAILS | now, level)
        if role == "flop":
            want = {p: 1 - kept if p.endswith("_N") else kept for p in outs}
        else:
            if not now[clock]:
                kept = now[data]
            want = {p: now[clock] & kept for p in outs}
        if step and any(level.get(p) != v for p, v in want.items()):
            return False
        pin = roll.choice(pins + pins[:2] * 2)
        now[pin] ^= 1
        if role == "flop":
            if any(not now[p] for p in pins[2:]):
                kept = 0
            elif pin == clock and now[clock]:
                kept = now[data]
    return True
