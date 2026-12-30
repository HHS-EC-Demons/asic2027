# SPDX-License-Identifier: Apache-2.0
"""plays all 1,000 protocols of check pair on two chips from our source, with same script and same serial timing as a board

usage thousand.py PART PARTS SEED [DRAW [MOST]] plays one share with a process for each core and leaves its logs in logs, DRAW
is randomness of a later round, whose protocols then play in place of our old ones, and only after a board has played these, or
a seed of our own for practice, and MOST plays only so many of these, all with short exchanges
usage thousand.py look plays one protocol, so a compiler learns which branches count
usage thousand.py foretell pair.csv writes what our compiler says of each protocol before any play, and how long this took
usage thousand.py until ended log ... tells verdicts once each log has all of its share, while damaged messages still play, or once
a file named ended is there
usage thousand.py table played.csv log ... writes verdicts of all logs, and compares these with what our compiler foretold
usage thousand.py compare board.log log ... compares each verdict of a board with that of our simulation
"""

import collections
import csv
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..")
sys.path.insert(0, BOARD)
import checks  # noqa: E402
import frames  # noqa: E402
import pair  # noqa: E402

CORES = os.cpu_count() or 4


def bench(numbers, seed, name, draw=None):
    """bench.py, or a packed file whose path is in FILE, on some protocols"""
    file = os.environ.get("FILE")
    return subprocess.Popen([sys.executable, "-B", *([file] if file else [f"{BOARD}/bench.py", "--board", "pair"]),
                             "--model", f"{BOARD}/build/plain/plain", "quiet", "--only", "pair", "--numbers", ",".join(map(str, numbers)),
                             "--seed", str(seed), "--log", name, *(["--draw", draw] if draw else [])],
                            env=os.environ | {"KHZ": "60000", "NEW": "1"}, stdout=subprocess.PIPE, text=True)


def shares(n, draw, most=None):
    """numbers in n shares which take about as long as each other, most are how many play, fast ones first"""
    text, took, out = pair.protocols(checks.asset("invented/draw.py"), draw)[0], [0.0] * n, [[] for _ in range(n)]
    for seconds, i in reversed(sorted((pair.TURNS * pair.seconds(pair.Sheet(text(i))) / 2 + 0.015, i) for i in range(pair.DRAWN))[:most]):
        k = took.index(min(took))
        out[k].append(i)
        took[k] += seconds
    return [sorted(some) for some in out]


def play(part, parts, seed, draw=None, most=None):
    os.makedirs("logs", exist_ok=True)
    mine = shares(int(parts) * CORES, draw or pair.SEED, most and int(most))[(part - 1) * CORES:part * CORES]
    runs = [bench(some, seed, f"logs/part{part}_{k}.log", draw) for k, some in enumerate(mine)]
    said = [run.communicate()[0] for run in runs]
    print(*("\n".join(some.splitlines()[-24:]) for some in said), sep="\n")
    return int(not all(re.search(r"(?m)^pair +passed", some) for some in said))     # who may fail, our source here holds no commit


def write(path, rows):
    with open(path, "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(pair.Row._fields)
        out.writerows(rows)


def foretell(path):
    """a row for each protocol from our compiler alone, and time this computer needs for both programs of each"""
    text, begin = pair.protocols(checks.asset("invented/draw.py"), pair.SEED)[0], time.time()
    rows = [pair.foretold(n, text(n)) for n in range(pair.DRAWN)]
    took, was = time.time() - begin, pair.rows(checks.asset("pair.csv").decode())
    write(path, rows)
    count, same = collections.Counter(r.verdict for r in rows), sum(was.get(int(r.number)) == r for r in rows)
    print(f"{took:.1f} s for 1,000 protocols, {count['works']} have both programs and {count[pair.STOPPED]} stop, {same:,} rows are as in pair.csv")
    return int(same != len(rows))


def read(names):
    """rows of both draws in raw logs, lines a person has to see, counts, seconds these took and what each draw came from"""
    rows, look, seen, took, seeds = {"": {}, "new ": {}}, [], collections.Counter(), collections.Counter(), {}
    for name in names:
        with open(name) as f:
            for line in f:
                m = re.match(r" *[\d.]+ \[pair\] (new |)(.*)", line)
                if not m:
                    continue
                draw, words = m.groups()
                once = re.match(r"(\d+) (\w+) (works|wrong|stopped) exchanges \d+ words \d+ driven apart (\d) levels (\w+) "
                                r"noticed (\d) of (\d) programs (\w+)", words)
                if once:
                    n, code, verdict, apart, levels, noticed, planted, programs = once.groups()
                    why = words.split(" because ", 1)[1].strip() if verdict == pair.STOPPED else ""
                    rows[draw][int(n)] = pair.Row(n, code, verdict, levels, programs.replace("none", ""), why)
                    seen.update({draw + "noticed": int(noticed), draw + "planted": int(planted), draw + "apart": int(apart)})
                    if "wrong" in (verdict, levels) or apart == "1" or noticed != planted:
                        look.append(line.strip())
                elif m := re.match(r"these protocols took ([\d.]+) s", words):
                    took[draw] += float(m[1])
                elif m := re.match(r"protocols drawn from (\w+)", words):
                    seeds[draw] = m[1]
                elif " damaged, " in words:
                    seen.update({draw + "damaged": 1, draw + "wrong words": " wrong word and then " in words,
                                 draw + "and then right": words.endswith("and then right")})
                    if " wrong word and then " in words or not words.endswith("and then right"):
                        look.append(line.strip())
                elif " stayed unnoticed, " in words or " wrong before any damage, " in words or "Error" in words:
                    look.append(line.strip())
    return rows, look, seen, took, seeds


def named(fields, said, sent=None):
    """words a host got as fields of a frame, or nothing if these make no frame"""
    said, out = list(said), {}
    for f in fields:
        if f.name:
            wide, n = f.bits > 16, pair.times(f, out if sent is None else sent)
            told = f.times or f.value is None
            if told and len(said) < n * (1 + wide):
                return {}
            out[f.name] = [said.pop(0) | (said.pop(0) << 16 if wide else 0) if told else f.value for _ in range(n)]
    return {} if said else out


def missed(text, line):
    """a check of wrong words beside that of right ones, since a check which is equal for both can not notice a mistake"""
    s = pair.Sheet(text)
    heard, dues, got, due = ([int(w) for w in some.split(", ") if w] for some in re.findall(r"\[([\d, ]*)\]", line)[-4:])
    what, fields, was, now = ("request", s.send, dues, heard) if heard != dues else ("answer", s.reply, due, got)
    sent = None if what == "request" else named(s.send, dues)
    sums = [[v for (v, _), f in zip(frames.words(s, fields, some), [f for f in fields for _ in some.get(f.name, [0])]) if not f.name]
            for some in (named(fields, was, sent), named(fields, now, sent)) if some]
    same = len(sums) == 2 and sums[0] == sums[1]
    return f"{what}, {s.check.kind} of {s.check.bits} bits, " + ("equal for right and wrong words" if same else f"not equal, {sums}")


def table(path, names):
    """a row for each protocol, and all which differ from rows we had"""
    both, look, seen, took, seeds = read(names)
    draw = "new " if both["new "] else ""
    rows, was = both[draw], {} if draw else pair.rows(checks.asset("pair.csv").decode())
    write(path, [rows[n] for n in sorted(rows)])
    count = collections.Counter((r.code, r.verdict, r.levels) for r in rows.values())
    print(f"{len(rows):,} protocols", *(f"{code} {verdict}, levels {levels}, {n}" for (code, verdict, levels), n in sorted(count.items())), sep="\n")
    text = pair.protocols(checks.asset("invented/draw.py"), seeds.get(draw, pair.SEED))[0]
    for line in look:
        print(line[:600])
        if " wrong word and then " in line:
            print("   ", missed(text(int(re.search(r"\] (?:new )?(\d+) ", line)[1])), line))
    print(dict(seen), f"and {took[draw] / 60:.2f} minutes on clocks of a board, without time a computer beside it needs")
    other = [n for n in rows if n in was and was[n] != rows[n]]
    print(len(was), "rows foretold by our compiler,", len(other), "other ones now", *other[:40])
    return int(len(rows) != pair.DRAWN or bool(was and other))


def until(ended, names):
    """how many verdicts of a share are as foretold, or whether none of a new draw is wrong"""
    def over(name):
        with open(name) as f:
            return "] these protocols took " in f.read().replace("] new ", "] ")
    while not os.path.exists(ended) and not all(os.path.exists(name) and over(name) for name in names):
        time.sleep(5)
    both, look, seen, _, _ = read(names)
    draw = "new " if both["new "] else ""
    rows, was = both[draw], {} if draw else pair.rows(checks.asset("pair.csv").decode())
    other = [n for n, r in rows.items() if (was[n] != r if was else "wrong" in (r.verdict, r.levels))]
    print(f"{len(rows)} protocols, {len(rows) - len(other)} " + ("as foretold" if was else "without a wrong one"), dict(seen))
    print(*(line[:600] for line in look), sep="\n")
    return int(not rows or bool(other) or not all(map(over, names)))


def compare(board, names):
    """verdicts, levels and programs of a board beside those of our simulation, for each draw both have played"""
    ours, theirs, off = read([board])[0], read(names)[0], 0
    for draw, what in ("", "old draw"), ("new ", "new draw"):
        both = sorted(ours[draw].keys() & theirs[draw].keys())
        other = [n for n in both if ours[draw][n] != theirs[draw][n]]
        print(f"{what}, a board played {len(ours[draw]):,} and our simulation {len(theirs[draw]):,}, "
              f"of {len(both):,} which both played {len(both) - len(other):,} are equal")
        for n in other:
            print(n, "board", *ours[draw][n][2:], "simulation", *theirs[draw][n][2:])
        off += len(other)
    return int(off > 0)


def main():
    what, *more = sys.argv[1:]
    if what == "look":
        run = bench([952, 294], 1, f"{BOARD}/build/plain/look.log")
        print(run.communicate()[0])
        return run.returncode not in (0, 1)
    if what == "foretell":
        return foretell(more[0])
    if what in ("until", "table", "compare"):
        return {"until": until, "table": table, "compare": compare}[what](more[0], more[1:])
    return play(int(what), *more)


if __name__ == "__main__":
    sys.exit(main())
