"""looks away of learn/ear.s at any moment around a level change, board/ears.py has to give each change back"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), *(os.path.join(HERE, "..", "..", d) for d in ("learn", "invented", "tools", "signals"))]
import ears                                                         # noqa: E402

TAPES = 3000


def word(level, clocks):
    return level << 12 | (clocks if clocks < 2048 else 0x800 | min(clocks // 64, 0x7FF))


def taped(first, moves, looks, back):
    """words our chip writes, and a look hides each change until our chip is back"""
    out, last, now, away = [word(first, 7)], 0, first, False
    todo = [(t, 0, v) for t, v in moves] + [(t, 1, None) for t in looks] + [(t + back, 2, None) for t in looks]
    for t, what, level in sorted(todo, key=lambda e: e[:2]):
        now = level if what == 0 else now
        away = what == 1 or away and what == 0
        if what or not away:
            out.append(word(ears.AWAY if away else now, t - last))
            last = t
    return out
