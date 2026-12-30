# SPDX-License-Identifier: Apache-2.0
"""levels made right after each description, without a chip, have to read right in frames.py, which notices planted mistakes

usage ideal.py DRAW ... where each draw is a seed of 1,000 protocols or a word old for our old ones
"""

import collections
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import checks  # noqa: E402
import frames  # noqa: E402
import pair  # noqa: E402


class Lowest(random.Random):
    """each word as low as its description lets this be, so many frames hold only zeros"""

    def randrange(self, a, b=None):
        return 0 if b is None else a

    def randint(self, a, b):
        return a


class Highest(random.Random):
    def randrange(self, a, b=None):
        return (a if b is None else b) - 1

    def randint(self, a, b):
        return b


def made(s, sent, answer, rnd):
    """an exchange as our recorder would hear this one, each change up to a clock late"""
    bit = pair.KHZ[0] * 1000 / s.rate
    unit = bit / 2 if s.code in ("clock", "manchester", "biphase") else bit
    now = {role: int(bool(s.select) and not s.select[0] if role == "select" else s.rest) for role in s.wires}
    send, reply = frames.words(s, s.send, sent), frames.words(s, s.reply, answer)
    role, start, out = "back" if "back" in s.wires else "data", 500 + (s.select[1] * bit if s.select else 0), []
    if s.code == "clock":
        want, give = frames.bits(s, send), frames.bits(s, reply)
        due = len(want) + (s.after[0] + len(give) if give else 0)
        ahead = start - (unit if s.kind == "first" else 0)      # a bit changes half a clock before an edge which takes this bit
        out += [(start + i * unit, "clock", (not s.rest) ^ (i & 1)) for i in range(2 * due)]
        out += [(ahead + i * bit, "data", b) for i, b in enumerate([*want, s.rest])]
        out += [(ahead + (due - len(give) + i) * bit + 1.5, role, b) for i, b in enumerate(give)]
        end = start + (2 * due - 1) * unit
    else:
        some, units = frames.moves(s, send)
        out += [(start + at * unit, "data", v) for at, v in some]
        end = start + units * unit
        if reply:
            some, units = frames.moves(s, reply)
            first = end + rnd.uniform(*s.after) * bit
            out += [(first + at * unit, role, v) for at, v in some]
            end = first + units * unit
    if s.select:
        out += [(start - s.select[1] * bit, "select", s.select[0]), (end + s.select[2] * bit, "select", not s.select[0])]
    seen = [(0, sum(now[r] << i for i, r in enumerate(s.wires)))]
    for t, r, v in sorted((int(t + rnd.random()), r, int(v)) for t, r, v in out):
        now[r] = v
        level = sum(now[r] << i for i, r in enumerate(s.wires))
        if level != seen[-1][1]:
            seen[len(seen) - (seen[-1][0] == t):] = [(t, level)]
    return seen


def read(s, sent, memory, seen):
    try:
        return frames.wrong(s, sent, pair.reply(s, sent, memory), seen, pair.KHZ[0])
    except pair.OURS as e:
        return f"{pair.BROKEN}, {type(e).__name__}, {e}"


def main():
    count, source = collections.Counter(), checks.asset("invented/draw.py")
    for draw in sys.argv[1:]:
        text, spoiled = pair.protocols(source, pair.SEED if draw == "old" else draw)
        for n in range(pair.DRAWN):
            s, fair = pair.Sheet(text(n)), [spoiled(n, role) for role in ("controller", "device")]
            count["planted"] += len(fair)
            for words, turns in ((random.Random(n), range(pair.TURNS)), (Lowest(), [2]), (Highest(), [2])):
                memory = [words.randrange(1 << 16) for _ in range(pair.PLACES)]
                for turn in turns:
                    sent = pair.request(s, words, turn)
                    seen = made(s, sent, pair.reply(s, sent, memory), random.Random(f"{n} {turn}"))
                    why = read(s, sent, memory, seen)
                    count["wrong" if why else "right"] += 1
                    if why:
                        print(draw[:8], n, s.code, why)
                    if len(turns) > 1:
                        fair = [(sheet, kind) for sheet, kind in fair if (read(sheet, sent, memory, seen) or pair.BROKEN).startswith(pair.BROKEN)]
            count["noticed"] -= len(fair)
            for _, kind in fair:
                print(draw[:8], n, s.code, "a mistake stayed unnoticed,", kind)
    count["noticed"] += count["planted"]
    print(f"{len(sys.argv) - 1} draws, {count['right']:,} exchanges read right and {count['wrong']:,} wrong, "
          f"{count['noticed']:,} of {count['planted']:,} planted mistakes noticed")
    return int(count["wrong"] > 0)


if __name__ == "__main__":
    sys.exit(main())
