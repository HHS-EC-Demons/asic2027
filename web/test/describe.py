"""what tools/describe.py says about texts from stdin, then drawn protocols as they are and with typing errors, a line of json each"""
import json
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "invented")]
import describe
import draw
from lines import Limit
from sheet import Mistake

WORDS = """wires code rate rest order lead parity stuff select send reply check gap uart plain flip manchester biphase
    pulse clock data back high low even odd ones zeros equal after check: poly init refin refout negate xor sum crc stop
    first second rise fall 0 1 2 3 7 8 9 16 17 31 32 33 64 100 999 1000 0x55 0xffff -1 +3 1_0 0b101 0o17 08 1.5 5% 2% 25%
    a:8 b:16 len:8=1..8 x:8*len y:8*len-1 s:4=status+1 t:8=memory[a] u:8*3 w:33 q:0 v:8=300 m:8=memory[a+1]^0x20 z:32=a+1
    after 2..6 5..2 3.. ..4 é:8 a:8=b..c""".split()
NUMBERS = 0, 1, 2, 5, 8, 15, 16, 24, 31, 32, 63, 255, 256, 999, 4096, 65535, 70000


def typo(r, text):
    lines = text.rstrip("\n").split("\n")
    for _ in range(r.choice((1, 1, 1, 2, 3))):
        i = r.randrange(len(lines))
        words = lines[i].split(" ")
        k = r.randrange(len(words))
        kind = r.randrange(9)
        if kind == 0:
            del words[k]
        elif kind == 1:
            words[k] = r.choice(WORDS)
        elif kind == 2:
            words.insert(k, r.choice(WORDS))
        elif kind == 3:
            lines.insert(i, r.choice(lines))
            continue
        elif kind == 4 and len(lines) > 1:
            del lines[i]
            continue
        elif kind == 5:
            words[k] = re.sub(r"\d+", lambda _: str(r.choice(NUMBERS)), words[k], count=1)
        elif kind == 6 and words[k]:
            c = r.randrange(len(words[k]))
            words[k] = words[k][:c] + r.choice("abz019:=*+-^.[]%# ") + words[k][c + 1:]
        elif kind == 7:
            words.append(r.choice(WORDS))
        else:
            r.shuffle(words)
        lines[i] = " ".join(words)
    return "\n".join(lines) + "\n"


def one(job):
    kind, seed, i = job
    text = seed if kind == "given" else draw.text(draw.draw(seed, i))
    if kind == "typed":
        text = typo(random.Random(f"{seed} {i}"), text)
    said = []
    for role in "controller", "device":
        try:
            program, _, poly = describe.write(text, role)
            said.append({"text": program, "poly": poly})
        except (Limit, Mistake) as e:
            said.append({"error": str(e), "limit": isinstance(e, Limit)})
    return json.dumps({"kind": kind, "i": i, "sheet": text, "said": said})


if __name__ == "__main__":
    seed, drawn, typed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    jobs = [("given", text, i) for i, text in enumerate(json.load(sys.stdin))]
    jobs += [("drawn", seed, i) for i in range(drawn)] + [("typed", seed, i) for i in range(typed)]
    with ProcessPoolExecutor() as pool:
        for line in pool.map(one, jobs, chunksize=10):
            print(line)
