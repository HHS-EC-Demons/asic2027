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


def torn(lines, rnd):
    """a recording with faults, so a learner gives up more often"""
    rows = [line.split() for line in lines]
    kind = rnd.randrange(5)
    if kind == 0:                       # a short one
        return [" ".join(rows[0][:rnd.randrange(1, 900)])]
    if kind == 1:
        rows = rnd.sample(rows, rnd.randrange(1, min(len(rows), 4) + 1))
    for row in rows:
        for _ in range(rnd.choice((1, 3, 10)) if kind > 1 and row else 0):
            i = rnd.randrange(len(row))
            if kind == 2:               # a change nobody heard
                del row[i:i + rnd.randrange(1, 3)]
            elif kind == 3:             # another time
                row[i] = f"{int(row[i], 16) ^ rnd.getrandbits(11):04x}"
            else:                       # another level
                row[i] = f"{int(row[i], 16) ^ 1 << rnd.randrange(12, 16):04x}"
            if not row:
                break
    return [" ".join(row) for row in rows if row]
