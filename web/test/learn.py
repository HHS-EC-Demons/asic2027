"""what learn/learn.py and learn/exam.py say about drawn protocols whose numbers come from stdin, a line of json each

usage learn.py seed way   way is paper, torn for paper with faults, or chip for our Verilog, which needs learn/build.sh
"""
import json
import random
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / name) for name in ("learn", "invented", "tools")]
import draw
import exam
import learn
import run
import talk
from bits import Wrong, answer, encode
from rule import Unknown
from sheet import Sheet

LONG = 600              # seconds a learner may take
FAST = 100_000          # bits in a second of a slowest protocol our Verilog plays, as others take it many minutes


def torn(lines, rnd):
    """a recording with faults, so a learner gives up more often, each word holds four levels and clocks since one before"""
    rows = [[int(x, 16) for x in line.split()] for line in lines]
    kind = rnd.randrange(12)
    if kind == 0:                       # a short one
        rows = [rows[0][:rnd.randrange(1, 900)]]
    elif kind == 1:                     # few lines
        rows = rnd.sample(rows, rnd.randrange(1, min(len(rows), 4) + 1))
    elif kind == 2:                     # many lines
        row, rows, at = rows[0], [], 0
        while at < len(row):
            rows.append(row[at:at + rnd.randrange(1, 400)])
            at += len(rows[-1])
    elif kind == 3:                     # an exchange again and again
        row = rows[0][:rnd.randrange(20, 400)]
        rows = [row * (4000 // len(row))]
    elif kind == 4:                     # noise
        rows = [[rnd.getrandbits(16) for _ in range(rnd.randrange(1, 600))] for _ in rows[:3]]
    elif kind < 7:                      # a wire which holds one level, or always has that of another
        a, b = rnd.sample(range(12, 16), 2)
        rows = [[x & ~(1 << a) | (x >> b & (kind == 6)) << a for x in row] for row in rows]
    for row in rows:
        for _ in range(rnd.choice((1, 3, 10)) if kind > 6 and row else 0):
            i = rnd.randrange(len(row))
            if kind == 7:               # a change nobody heard
                del row[i:i + rnd.randrange(1, 3)]
            elif kind == 8:             # another time
                row[i] ^= rnd.getrandbits(11)
            elif kind == 9:             # another level
                row[i] ^= 1 << rnd.randrange(12, 16)
            elif kind == 10:            # a short pulse
                now = row[i] & 0xF000
                row[i + 1:i + 1] = [now ^ 1 << rnd.randrange(12, 16) | rnd.randrange(1, 40), now | rnd.randrange(1, 40)]
            else:                       # another clock from here on
                pace = rnd.uniform(0.7, 1.4)
                row[i:] = [x & 0xF800 | min(int((x & 0x7FF) * pace), 0x7FF) for x in row[i:]]
            if not row:
                break
    return [" ".join(f"{x:04x}" for x in row) for row in rows if row]


def tried(f, *more):
    try:
        return f(*more)
    except Wrong as e:
        return f"# {e}"


def paired(true, learned, scale, rnd):
    """values of a true description in a learned one, and new values of this one in a true one"""
    t, s = Sheet(true), Sheet(learned)
    pair, rows, memory = tried(exam.Pair, t, s, scale), [], [rnd.getrandbits(16) for _ in range(64)]
    for turn in range(0 if isinstance(pair, str) else 4):
        v = exam.draw(t, turn, rnd)
        ask, say = encode(t, t.send, v), encode(t, t.reply, answer(t, v, memory)) if t.reply else ""
        got = tried(pair.heard, ask, say)
        rows.append(row := {"v": v, "ask": ask, "say": say, "got": got})
        if isinstance(got, str):
            continue
        w, back = got
        row["words"] = [exam.words(s.send, w), None if back is None else exam.words(s.reply, back)]
        fixed = {f.name for f in s.send if not f.name or f.value is not None} | exam.counts(s)
        row["new"] = {name: x if name in fixed else [rnd.getrandbits(f.bits) for _ in x]
                      for f in s.send if f.name for name, x in [(f.name, w[f.name])]}
        row["asked"] = tried(pair.asked, row["new"])
    return {"pair": pair if isinstance(pair, str) else "", "memory": memory, "rows": rows}


def one(seed, i, way):
    name, drawn = f"{seed}/{i}", draw.draw(seed, i)
    if way == "chip" and drawn["rate"] < FAST:
        return None
    text, rnd = draw.text(drawn), random.Random(f"{name}/{way}")
    side = talk.Side(text, name)
    side.all()
    lines = run.recorded(side, name)[0] if way == "chip" else talk.record(side, name)
    if way == "torn":
        lines = torn(lines, rnd)
    out = {"name": name, "way": way, "text": text, "scale": side.scale, "lines": lines, "pairs": None}
    start = time.perf_counter()
    signal.alarm(LONG)
    try:
        out["said"] = learn.learn(lines)
    except Unknown as e:
        out["said"] = f"# {e}"
    except Exception as e:
        out["said"] = f"! {type(e).__name__} {e}"
    signal.alarm(0)
    out["seconds"] = time.perf_counter() - start
    if out["said"][:1] not in "#!":
        out["pairs"] = paired(text, out["said"], side.scale, rnd)
    return out


def late(*_):
    raise TimeoutError(f"more than {LONG} seconds")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, late)
    for line in sys.stdin:
        print(json.dumps(one(sys.argv[1], int(line), sys.argv[2])), flush=True)
