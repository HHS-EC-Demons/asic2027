"""looks away of learn/ear.s at any moment around a level change, board/ears.py has to give each change back"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), *(os.path.join(HERE, "..", "..", d) for d in ("learn", "invented", "tools", "signals"))]
import ears                                                         # noqa: E402
from tracks import taped                                            # noqa: E402

TAPES = 3000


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


def together(moves, looks, back):
    """two levels which change during one look, so nobody knows their order"""
    return any(sum(at <= t <= at + back for t, _ in moves) > 1 for at in looks)


def agrees(first, moves, words, back):
    """does one more recording of a same part, without a look, fit behind one with looks"""
    talk = [words[:1], *ears.split(ears.cleaned(words))]
    try:
        return ears.joined(talk, taped(first, moves, [], back), 0, len(moves), True) == talk
    except ears.Torn:
        return False


rnd, wrong, tapes, pairs, apart = random.Random(5), 0, 0, 0, 0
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
            elif not together(moves, looks, back):
                pairs += 1
                apart += not agrees(first, moves, words, back)
print(f"{tapes - wrong} of {tapes} tapes give each level change back")
print(f"{pairs - apart} of {pairs} tapes fit one without a look")
sys.exit(wrong + apart > 0)
