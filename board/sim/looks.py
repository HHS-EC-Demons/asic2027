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


def talk(rnd, wires, now):
    """six bits on one wire, or on two wires which move close to each other"""
    t, out = 5000, []
    for _ in range(6):
        t += rnd.choice((2100, 2500, 9000))
        now ^= 1
        out.append((t, now))
        if wires == 2 and rnd.random() < 0.6:
            now ^= 2
            out.append((t + rnd.choice((2, 3, 4, 9, 40, 700)), now))
    return out


def hidden(moves, looks, back):
    """levels which came and went during one look, so nobody can know these"""
    return [any(at <= t and after <= at + back for at in looks) for (t, _), (after, _) in zip(moves, moves[1:] + [(1 << 30, 0)])]


rnd, wrong, tapes = random.Random(5), 0, 0
for wires, first in ((1, 15), (1, 14), (2, 15), (2, 14), (2, 13), (2, 12)):
    for _ in range(TAPES):
        moves = talk(rnd, wires, first)
        looks = sorted(t + rnd.randrange(-8, 9) for t, _ in rnd.sample(moves, 2))
        if looks[1] - looks[0] < 60:
            continue
        for back in (3, 4):
            words = taped(first, moves, looks, back)
            tapes += 1
            got = [w[-1] >> 12 for w in ears.split(ears.cleaned(words))]
            if len(got) != len(moves) or any(a != v and not h for a, (_, v), h in zip(got, moves, hidden(moves, looks, back))):
                wrong += 1
                if wrong < 4:
                    print("lost or made up a change", moves, looks, [f"{w:04x}" for w in words])
print(f"{tapes - wrong} of {tapes} tapes give each level change back")
sys.exit(wrong > 0)
