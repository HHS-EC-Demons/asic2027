#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plays each case of our larger blind test through our bridge into our chip in simulation, for answers a board has to give

usage expect.py part parts out.csv
      expect.py pins part parts out.csv, only answers which change with other delays of both real pins, beside those of lottery.csv
      expect.py base part parts out.csv, first answers with usual delays of both real pins only
      expect.py align, tells how long our chip hears silence before our levels begin
      expect.py fits n, whether levels which this simulation makes itself give same words as those of our player
      expect.py table lottery.csv parts of all tasks
      expect.py why play frames parts of all tasks, plays names which no edge explains as in our blind test, but its host reads as here
      expect.py check part parts, then delays of both real pins if not 01/01, or chance for a delay by chance of each edge, or inside
      expect.py again bench.log, plays levels which a board heard for each device whose answer differed, and compares words
      expect.py beside bench.log, counts devices whose two real pins ever move at once, and how late each edge came beside one of its neighbour
      expect.py crowd bench.log, looks for other delays of edges which come on one clock through both real pins, until an answer is as on a board
"""

import collections
import csv
import functools
import itertools
import math
import multiprocessing
import os
import random
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import checks  # noqa: E402
import line  # noqa: E402
import lottery  # noqa: E402

CASES = os.path.join(HERE, "..", "..", "docs", "signals", "blind_lottery.csv")
KEY = ["kind", "seed", "start", "free"]


class Port:
    """a serial line which takes no time, with methods of line.Port"""

    gap, wait, long = 0.0003, 1, 0.05

    def __init__(self, exe):
        self.sim = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.out, self.own, self.clocks = b"", [], 0
        self.delay(lottery.PINS[0])

    def delay(self, pins):
        """clocks of a rise and a fall through both real pins, or each edge by chance"""
        first, second = (pins if "/" in pins else "00/00").split("/")
        self.late = int(first[0]) | int(second[0]) << 1 | int(first[1]) << 2 | int(second[1]) << 3 | (pins == "chance") << 4

    def write(self, data):
        self.out += data

    def read(self, n, _, words=0, stop=0):
        self.sim.stdin.write(struct.pack("<6I", len(self.out), n, words, stop, self.late, len(self.own)) + self.out
                             + b"".join(struct.pack("<2I", *change) for change in self.own))
        self.sim.stdin.flush()
        self.out, self.own = b"", []
        size, self.went = struct.unpack("<2I", self.sim.stdout.read(8))
        got = self.sim.stdout.read(size)
        self.at = struct.unpack(f"<{size}I", self.sim.stdout.read(4 * size))
        self.clocks += self.at[-1] if size else 0
        return got

    def now(self):
        """seconds on a clock of our chip, which no byte to our bridge takes"""
        return self.clocks / 60e6


class Board:
    """our chip with nine.s, on our bridge"""

    def __init__(self, log=print):
        self.port = Port(os.path.join(HERE, "..", "build", "fast", "fast"))
        self.b = line.Bench(self.port)
        self.b.board, self.b.khz, self.b.baud = 3, 60000, 1000000
        self.b.hello = lambda bauds: self.b        # this line has one rate and loses nothing
        self.run = checks.Run(self.b, None, None, random.Random(1), log)
        prog = self.run.build("nine")
        self.run.load(prog)
        self.begin, self.late = lottery.starts(prog), None

    def play(self, case, pins=lottery.PINS[0], back=1, stop=0, own=False):
        """words of a case with a place for each, fewer if it ends soon after a name"""
        self.port.delay(pins)
        self.port.write(lottery.command(case, [40 + wire for wire in case.order] if own else (0, 1, 30, 31), self.begin, back))
        _, first, end = lottery.places(case, self.begin, back)
        got = self.port.read(end, 0, first, stop)
        assert stop or lottery.split(got, case, self.begin, back), case.row
        told = got[first:]
        words = [(i // 3, told[i + 1] << 8 | told[i + 2]) for i in range(0, len(told) - 2, 3) if told[i] & 1]
        at = [self.port.at[first + 3 * i + 2] - self.port.went for i, _ in words]
        assert at == [lottery.PULL + i * lottery.SLOT for i, _ in words], (at[:3], words[:3])
        return words

    def recorded(self):
        """all changes our recorder has, as bytes"""
        n = int.from_bytes(self.b.ask(b"N", 2), "big")
        return self.b.ask(b"D" + n.to_bytes(2, "big"), 4 * n + 1)[:-1]

    def spoil(self, r):
        """random words on a tape and where our chip keeps words of its threads"""
        self.b.write(256, [r.getrandbits(16) for _ in range(224)])
        self.b.write(512, [r.getrandbits(16) for _ in range(512)])


def key(row):
    return tuple(row[k] for k in KEY)


@functools.lru_cache(None)
def before():
    """first answers of our blind test"""
    with open(CASES) as f:
        return {key(r): r for r in lottery.rows(f.read())}


def first(some):
    """rows of one wave, levels end soon after a name, and one in eight plays once more with spoilt memory"""
    out = []
    for row in some:
        ms = ""
        if row["ms"]:           # most names come in same slot as in our blind test, and else a whole play tells when
            slot = math.ceil((float(row["ms"]) * 60000 + 850 + lottery.FIRST - lottery.PULL) / lottery.SLOT) + 1
            ms = f"{(lottery.PULL + slot * lottery.SLOT - lottery.FIRST) / 60000:.3f}"
        for _ in range(4):
            case = lottery.made([row | {"ms": ms}])[0]
            got = lottery.answer(case, board.play(case))
            if got["ms"] == ms:
                break
            ms = "" if ms else got["ms"]
        assert got["ms"] == ms, (row, got)
        spoilt = ""
        if int(row["seed"]) % 8 == 0:
            board.spoil(random.Random(f"{row}"))
            spoilt = int(lottery.answer(case, board.play(case, back=9)) != got)
        out.append({k: row[k] for k in KEY} | {"pins": lottery.PINS[0], "spoilt": spoilt} | got)
    return out


def others(some):
    """rows of one wave for each other delay of both real pins which changes an answer, levels heard before need no new play

    one more row tells what our chip says to levels exactly as sent, if its name differs from our blind test but came before a cut
    """
    out = []
    for case in lottery.made(some):
        assert case.sum == case.row["input"], case.row
        usual = {k: case.row[k] for k in lottery.ANSWER}
        known = {tuple(lottery.sent(case, lottery.PINS[0], 9999)): usual}
        for pins in lottery.PINS[1:]:
            levels = tuple(lottery.sent(case, pins, 9999))
            if levels not in known:
                known[levels] = lottery.answer(case, board.play(case, pins))
            if any(known[levels][k] != usual[k] for k in lottery.SAME):
                out.append({k: case.row[k] for k in KEY} | {"pins": pins} | known[levels])
        was = before()[key(case.row)]
        if was["answer"] != usual["answer"] and not is_cut(case, was):
            out.append({k: case.row[k] for k in KEY} | {"pins": "exact"} | exact(case))
    return out


def after(case, row):
    """whether a name came only after an end of these levels"""
    return bool(row["ms"]) and float(row["ms"]) * 60000 > case.clocks - lottery.FIRST


def is_cut(case, was):
    """whether this end alone may change a name of our blind test"""
    return after(case, case.row) or not case.row["answer"] and after(case, was)


def cause(case, was, others):
    """why a name is another one than in our blind test, if a play without late falls or with levels as sent agrees until its levels end"""
    def agrees(row):
        return row["answer"] == was["answer"] or not row["answer"] and after(case, was)
    if is_cut(case, was):
        return "cut"
    return "late falls" if agrees(others.get("11/11", case.row)) else "close edges" if agrees(others.get("exact", case.row)) else "other"


def as_sent(case):
    """levels of our blind test, and clocks of all"""
    kind, seed = case.row["kind"], int(case.row["seed"])
    return lottery.cases.case({"ethernet": "eth"}.get(kind, kind), seed, case.row["start"] != "rest", case.row["free"] == "noise", 40, seed % 2)[:2]


def exact(case):
    """an answer to levels as sent, where our player moves no close edges apart and no fall is late"""
    levels, was = [], lottery.rest(case)
    for clock, level in as_sent(case)[0]:
        if clock < case.clocks - lottery.FIRST and level & 15 != was:
            was = level & 15
            levels.append((clock + lottery.FIRST + 1, was))
    if not board.late:
        board.late = aligned(brief(), lottery.PINS[0])[1]
    return lottery.answer(case, own(case, levels, board.late)[0])


def every(some):
    """all rows of one wave"""
    out = first(some)
    return out + others(out)


def start():
    global board
    board = Board()


def play(one, rows, part, parts, out):
    waves = collections.defaultdict(list)
    for row in rows:
        waves[row["kind"], row["seed"]].append(row)
    waves = random.Random(1).sample(list(waves.values()), len(waves))[part - 1::parts]
    with multiprocessing.Pool(os.cpu_count(), start) as pool, open(out, "w", newline="") as f:
        file = csv.DictWriter(f, [*KEY, "pins", *lottery.ANSWER, "spoilt"], lineterminator="\n")
        file.writeheader()
        for i, some in enumerate(pool.imap(one, waves)):
            file.writerows(some)
            f.flush()
            if i % 20 == 0:
                print(i, "of", len(waves), "waves,", len(some), "rows of a last one", some[:1], flush=True)


def table(out, files):
    """our file for a board, tables of what changed against our first result, and of what other delays of real pins change"""
    old, new, more = before(), {}, collections.defaultdict(dict)
    for name in files:
        for r in csv.DictReader(open(name)):
            if r["pins"] == lottery.PINS[0]:
                new[key(r)] = r
            else:
                more[key(r)][r["pins"]] = r
    new = new or {key(r): r for r in lottery.rows(checks.asset("lottery.csv").decode())}
    assert len(new) == len(old) == 8640 and new.keys() == old.keys(), len(new)
    kinds, unnamed = [*dict.fromkeys(k[0] for k in old), None], {k: lottery.made([r])[0] for k, r in new.items() if not r["answer"]}
    apart = {k: (c := unnamed.get(k) or lottery.made([r])[0], cause(c, old[k], more[k])) for k, r in new.items() if r["answer"] != old[k]["answer"]}
    print("kind, cases, right, no name, wrong, of no name cut at 4096 entries, before right, no name, wrong")
    for kind in kinds:
        mine = [k for k in old if kind in (None, k[0])]
        now = collections.Counter(new[k]["verdict"] for k in mine)
        was = collections.Counter(old[k]["verdict"].replace("undecided", "no name") for k in mine)
        cut = sum(k in unnamed and len(unnamed[k].entries) == 3 * lottery.MOST for k in mine)
        print(kind or "all", len(mine), *(now[v] for v in ("right", "no name", "wrong")), cut, *(was[v] for v in ("right", "no name", "wrong")))
    print("\ncases with another name than before, and why")
    for k, (case, why) in apart.items():
        if why != "cut":
            print(why, *k, *(f"{w} {q['ms']} {q['answer'] or 'no name'}," for w, q in (("now", new[k]), ("before", old[k]))),
                  *(f"{p} {q['ms']} {q['answer'] or 'no name'}," for p, q in more[k].items() if p in ("11/11", "exact")),
                  f"levels end at {(case.clocks - lottery.FIRST) / 60000:.3f}")
    for kind in kinds:
        print(kind or "all", {c: n for c in ("cut", "late falls", "close edges", "other")
                              if (n := sum(why == c and kind in (None, k[0]) for k, (_, why) in apart.items()))})
    sooner = sorted(float(r["ms"]) - float(old[k]["ms"]) for k, r in new.items() if r["answer"] and r["answer"] == old[k]["answer"])
    print("ms of a name against before", [round(sooner[int(q * (len(sooner) - 1))], 3) for q in (0, .01, .1, .5, .9, .99, 1)])
    print("\nkind, then cases whose words change with real pins", *lottery.PINS[1:], "and cases whose name changes with any")
    for kind in kinds:
        mine = [(new[k], more[k]) for k in old if kind in (None, k[0])]
        print(kind or "all", *(sum(p in m for _, m in mine) for p in lottery.PINS[1:]),
              sum(any(p in m and m[p]["answer"] != r["answer"] for p in lottery.PINS[1:]) for r, m in mine))
    print("\nreal pins, then right, no name, wrong")
    for pins in lottery.PINS:
        now = collections.Counter(more[k].get(pins, r)["verdict"] for k, r in new.items())
        print("pins", pins, *(now[v] for v in ("right", "no name", "wrong")))
    for k in old:
        for pins, r in more[k].items():
            if pins != "exact" and r["answer"] != new[k]["answer"]:
                print("name", *k, "with", pins, r["verdict"], r["ms"], r["answer"], "and else", new[k]["verdict"], new[k]["ms"], new[k]["answer"])
    if any(r.get("spoilt") for r in new.values()):
        print("spoilt memory changes", *(sum(r["spoilt"] == v for r in new.values()) for v in ("1", "0")), "of those with and without a change")
    with open(out, "w", newline="") as f:
        file = csv.DictWriter(f, [*KEY, "pins", *lottery.ANSWER], extrasaction="ignore", lineterminator="\n")
        file.writeheader()
        for k in old:
            file.writerow(new[k] | {"pins": lottery.PINS[0]})
            file.writerows(more[k][p] for p in lottery.PINS if p in more[k])


READS = [{"LATER": str(lottery.PULL - lottery.FIRST - 192 + lottery.SLOT * i // 16), "EVERY": str(lottery.SLOT - 192)} for i in range(16)]


def blind(task):
    """a name and its ms for levels of a case as our blind test plays these, whose host needs 192 clocks for a read and reads all the time

    or while this host begins LATER, and rests for some clocks after EVERY read
    """
    exe, frames, row, reads = task
    at, end = as_sent(lottery.made([row])[0])
    with tempfile.NamedTemporaryFile() as f:
        f.write(b"".join(struct.pack("<2I", *change) for change in at))
        f.flush()
        out = subprocess.run([exe, frames, f.name, str(end), "1"], env=reads, capture_output=True, text=True, check=True).stdout
    words = [(int(t), int(w, 16)) for t, w in (row.split() for row in out.splitlines() if row[0].isdigit())]
    answer, _ = lottery.readers.READERS["nine"].read([w for _, w in words])
    return (f"{words[1][0] / 60000:.3f}", lottery.readers.told([answer])) if answer else ("", "")


def why(exe, frames, files):
    """each case whose other name no edge explains, in our blind test's own player with its own levels, while a host reads as seldom as here"""
    others, bad = collections.defaultdict(dict), 0
    for name in files:
        for r in csv.DictReader(open(name)):
            others[key(r)][r["pins"]] = r
    with multiprocessing.Pool(os.cpu_count()) as pool:
        for row in lottery.rows(checks.asset("lottery.csv").decode()):
            was = before()[key(row)]
            if row["answer"] == was["answer"]:
                continue
            case = lottery.made([row])[0]
            if cause(case, was, others[key(row)]) != "other":
                continue
            first, *names = pool.map(blind, [(exe, frames, row, reads) for reads in ({}, *READS)], 1)
            assert first == (was["ms"] and f"{float(was['ms']):.3f}", was["answer"]), (first, was)
            end = (case.clocks - lottery.FIRST) / 60000
            same = sum(answer == row["answer"] if row["answer"] else not ms or float(ms) > end for ms, answer in names)
            bad += not same
            print("why", *key(row), "before", *first, "| here", row["ms"], row["answer"] or "no name", f"until levels end at {end:.3f}",
                  f"| as here for {same} of {len(names)} clocks at which a host of our blind test begins to read as seldom |",
                  *(f"{ms} {answer or 'no name'}," for ms, answer in names), flush=True)
    return int(bad > 0)


def check(share):
    """check lottery as on a real board, with every n-th turn of all devices"""
    lines, turns = [], lottery.turns
    run = Board(lambda *words: lines.append(" ".join(map(str, words)))).run
    inside = share[2] == "inside"
    run.port.delay(lottery.PINS[0] if inside else share[2])
    run.real, run.minutes, lottery.turns = True, 1e9, lambda rows, rnd: turns(rows, rnd)[share[0]::share[1]]
    try:
        end = checks.hidden_inside(run) if inside else checks.hidden(run)
    except checks.Fail as e:
        end = f"failed, {e}"
    return end, lines


def whole(part, parts, pins):
    tasks, good = os.cpu_count(), True
    with multiprocessing.Pool(tasks) as pool:
        for end, lines in pool.imap(check, [(part - 1 + parts * i, parts * tasks, pins) for i in range(tasks)]):
            print(end, *[t[:400] for t in lines if re.search("differ|lost|once|took|pads|pins|changes", t)], sep="\n", flush=True)
            with open("check.log", "a") as f:
                f.write("\n".join(lines) + "\n")
            good &= not end.startswith("failed") and not any("lottery pads" in t and "other" in t for t in lines)
    return int(not good and pins != "chance")


def as_heard(case, heard, late, pins, at=()):
    """levels as a board heard these and behind its last one as sent, and whether it heard all

    at says which of its two clocks some edges have for our chip alone, which catches a wire with other flip-flops than our recorder

    clocks of our player count from there on, and our recorder began so many clocks sooner
    """
    first = lottery.rest(case)
    ours, theirs = lottery.edges(lottery.sent(case, pins, 9999), first), lottery.edges(heard, first)
    near = {(wire, v, t + late + d) for wire, one in enumerate(ours) for t, v in one for d in (-1, 0, 1)}
    assert 2 * sum((wire, v, t) in near for wire, two in enumerate(theirs) for t, v in two) > len(heard), "these are other levels"
    moves, every = collections.defaultdict(int), True
    for wire, (one, two) in enumerate(zip(ours, theirs)):
        more = len(two) - sum(t + late <= heard[-1][0] for t, _ in one)     # 2 for each pulse which nobody sent
        rest = one[len(two) - max(more, 0) // 2 * 2:]
        every &= not rest
        for clock, _ in [(t - late, v) for t, v in two] + rest:
            moves[clock] ^= 1 << wire
    for (clock, place), after in dict(at).items():
        wire = 1 << case.order[place]
        if (moves[clock] ^ moves[clock + 1]) & wire and not moves[clock + after] & wire:
            moves[clock] ^= wire
            moves[clock + 1] ^= wire
    out, level = [], first
    for clock in sorted(moves):
        level ^= moves[clock]
        out.append((clock, level))
    return out, every


def own(case, levels, late=0):
    """words of our chip, and what it heard, if exactly these levels come in, so pads and wires of a board play no part"""
    board.port.own = [(0, lottery.rest(case))] + [(t - late, v) for t, v in levels]
    return board.play(case, own=True), lottery.heard(board.recorded(), case)


def brief():
    """a case with few changes"""
    return lottery.made([next(r for r in lottery.rows(checks.asset("lottery.csv").decode()) if r["kind"] == "usb")])[0]


def aligned(case, pins):
    """clocks from our player to our recorder, and those by which levels on pins 40 to 43 come sooner, for same words from both"""
    levels, usual = lottery.sent(case, pins, 9999), (board.play(case, pins), lottery.heard(board.recorded(), case))
    recorder, late = usual[1][0][0] - levels[0][0], own(case, levels)[1][0][0] - usual[1][0][0]
    for what, one, two in zip(("words", "levels"), usual, own(case, levels, late)):
        one, two = one[:4090], two[:4090]       # our recorder is full at 4096, and up to 4 of these are older than a case
        at = next((i for i, (a, b) in enumerate(zip(one, two)) if a != b), min(len(one), len(two)))
        near = slice(max(0, at - 2), at + 4)
        assert one == two, (*(case.row[k] for k in KEY), pins, late, what, len(one), len(two), "from", at, one[near], two[near])
    return recorder, late


def again(path):
    """each answer of a board which differed, once our chip in simulation hears same levels on same clocks as this board"""
    start()
    rows = {key(r): r for r in lottery.rows(checks.asset("lottery.csv").decode())}
    with open(path) as f:
        log = f.read()
    begin, name = r"^(?: *[\d.]+ \[lottery\] )?", r"(\w+) (\d+) (rest|mid traffic) (\w+)"
    pins = [p for p in re.findall(rf"{begin}real pins (\S+) clocks", log, re.M) if p in lottery.PINS]
    pins = pins[0] if pins else lottery.PINS[0]
    found = {"first": re.findall(rf"{begin}{name} .* different \S+\n{begin}different, .* and words here ?(.*)(?:\n{begin}(?:other levels|both first pins .* levels here) (.*))?$",
                                 log, re.M),
             "second": re.findall(rf"{begin}once more {name} words (.*?) ?levels (.*)$", log, re.M)}
    recorder, late = aligned(brief(), pins)
    bad = 0
    for what, some in found.items():
        count = collections.Counter()
        for *k, words, heard in some:
            case = lottery.made([rows[tuple(k)]])[0]
            words = [(int(i), int(w, 16)) for i, w in (t.split(":") for t in words.split())]
            heard = [(int(t), int(v, 16)) for t, v in zip(*[iter(heard.split())] * 2)]
            levels, every = as_heard(case, heard, recorder, pins) if heard else (lottery.sent(case, pins, 9999), False)
            got, seen = own(case, levels, late)
            assert seen == [(t + recorder, v) for t, v in levels[:len(seen)]], k
            count["all", every] += 1
            count["equal", every] += got == words
            if got != words:
                bad += every
                print(what, *k, "still differs, with", "all levels of this board" if every else "its first levels", got)
        for every in (True, False):
            print(f"{what} plays, {count['equal', every]} of {count['all', every]} which differed have equal words in simulation with",
                  "all levels" if every else "first levels", "as this board heard them")
    return int(bad > 0)


def besides(task):
    """for devices of one wave whether both real pins ever move at once, and clocks of each edge there if our log has its levels"""
    some, said = task
    crowd, late = collections.Counter(), collections.Counter()
    for case in lottery.made([row for row in some if key(row) in said]):
        *told, heard, _ = said[key(case.row)]
        same = told == [case.row[k] for k in ("verdict", "words", "told")]
        crowd["both at once" if lottery.crowded(case) else "never at once", "equal" if same else "different"] += 1
        first = lottery.rest(case)
        ours, theirs = lottery.edges(lottery.sent(case, "11/11", 9999), first), lottery.edges(heard, first)
        begin = next((theirs[w][0][0] - ours[w][0][0] for w in case.order[2:] if len(theirs[w]) > 1), None)
        for place, wire in enumerate(case.order[:2]) if begin is not None else ():
            other = dict(ours[case.order[1 - place]])
            for (clock, level), (came, now) in zip(ours[wire], theirs[wire]):
                if level != now or abs(came - begin - clock) > 2:
                    break           # a pulse too short for a real pin
                near = {None: "alone", level: "with an equal one"}.get(other.get(clock), "against another one")
                late[place, "rise" if level else "fall", near, came - begin - clock + 1] += 1
    return crowd, late


def answers(path):
    """verdict, count of words and their hash for each device in one log, levels it wrote down, and delays which fit all it recorded"""
    said = {}
    with open(path) as f:
        for line in f:
            if m := re.search(SAID, line):
                *now, a, b, c, pins = m.groups()
                said[tuple(now)] = a, b, c, [], pins
            elif "[lottery] other levels " in line or " levels here " in line:
                heard = line.split(" levels ")[-1].removeprefix("here ").split()
                said[tuple(now)][3].extend((int(t), int(v, 16)) for t, v in zip(*[iter(heard)] * 2))
    return said


def beside(path):
    """tables of all this for one log"""
    waves, crowd, late, said = collections.defaultdict(list), collections.Counter(), collections.Counter(), answers(path)
    for row in lottery.rows(checks.asset("lottery.csv").decode()):
        waves[row["kind"], row["seed"]].append(row)
    with multiprocessing.Pool(os.cpu_count()) as pool:
        for one, two in pool.imap_unordered(besides, [(some, {key(r): said[key(r)] for r in some if key(r) in said}) for some in waves.values()]):
            crowd += one
            late += two
    for what in ("never at once", "both at once"):
        print(f"both real pins {what}, {crowd[what, 'equal']:,} answers equal with delays of a lone edge and {crowd[what, 'different']} different")
    for place, edge, near in sorted({k[:3] for k in late}):
        print(f"pin {place} {edge} {near},", ", ".join(f"{late[place, edge, near, d]:,} times {d} clocks" for d in range(-1, 4) if late[place, edge, near, d]))


SAID = r"\[lottery\] (\w+) (\d+) (rest|mid traffic) (\w+) \w{6} (right|no name|wrong) \S+ (\d+) (\w{6}) (?:equal|different) (\S+)"
# run 4 heard so large a part of these edges on another clock than a lone one, both real pins move on one clock there, and hardly any others
SEEN = {"pin 1 fall with an equal one": 0.82, "pin 0 fall with an equal one": 0.71, "pin 1 rise against another one": 0.39}
ASIDE = 600                     # plays of one device with other delays
KEPT = 470                      # changes of each device which our bridge gave back, up to 3 more


def kinds(case):
    """edges of both real pins on one clock, as clock and place, by place, by rise or fall and by what our other pin does"""
    pairs, out = set(lottery.crowded(case)), collections.defaultdict(set)
    for clock, now in lottery.sent(case, "00/00", 9999):
        for place in (0, 1) if clock in pairs else ():
            up, other = now >> case.order[place] & 1, now >> case.order[1 - place] & 1
            out[f"pin {place} {'rise' if up else 'fall'} {'with an equal one' if up == other else 'against another one'}"].add((clock, place))
    return out


def aside(task):
    """edges of both real pins on one clock which need another delay for an answer of a board, behind all levels which it recorded

    first none, then all of one, two or three kinds which moved on this board, then one of these alone, and some by chance
    then our chip may hear edges on another clock than our recorder, whole kinds first, and at last any edge may move
    """
    row, want, heard, fits = task
    case, r, pins = lottery.made([row])[0], random.Random(f"{row}"), lottery.PINS[0]
    if not board.late:
        board.recorder, board.late = aligned(brief(), pins)
    if fits in lottery.PINS:        # then our log has no levels
        heard = [(t + board.recorder, v) for t, v in lottery.sent(case, fits, 9999)[:KEPT]]
    last, of = heard[-1][0] - board.recorder, {e: k for k, v in kinds(case).items() for e in v}
    moved = {e: int(" rise " in k) for e, k in of.items()}      # a lone fall comes one clock later, and a lone rise does not
    known, rest = [[e for e in sorted(of) if (e[0] > last) == late] for late in (False, True)]
    some = [names for n in (1, 2, 3) for names in itertools.combinations(SEEN, n)]
    tries = [("levels it heard", {})]
    tries += [(" and ".join(names), {e: moved[e] for e in rest if of[e] in names}) for names in some]
    tries += [("one alone", {e: moved[e]}) for e in rest if of[e] in SEEN]
    tries += [("some by chance", {e: moved[e] for e in rest if r.random() < SEEN.get(of[e], 0)}) for _ in range(ASIDE // 2)]
    for names in some + [(k,) for k in sorted(set(of.values()) - set(SEEN))]:
        for how in itertools.product((1, 0), repeat=len(names)):
            what = " and ".join(f"{name} {'on another clock than' if h else 'as'} a lone one" for name, h in zip(names, how))
            tries.append((f"for our chip alone {what}", {e: moved[e] if h else 1 - moved[e] for name, h in zip(names, how) for e in of if of[e] == name}))
    tries += [("for our chip alone one edge", {e: after}) for e in known for after in (0, 1)]
    tries += [("any one alone", {e: moved[e]}) for e in rest if of[e] not in SEEN]
    tries += [("any by chance", {e: moved[e] for e in rest if r.random() < (n % 4 + 1) / 6}) for n in range(ASIDE // 2)]
    for n, (what, at) in enumerate(tries):
        got = lottery.answer(case, own(case, as_heard(case, heard, board.recorder, pins, at)[0], board.late)[0])
        if [got[k] for k in ("verdict", "words", "told")] == want:
            break
    else:
        what, at = "", ()
    return row, want, len(lottery.crowded(case)), len(heard), what, len(at), n + 1


def crowd(path):
    """each answer of a board which our simulation with delays of a lone edge does not give, and which crowded edges explain it"""
    rows, said = {key(r): r for r in lottery.rows(checks.asset("lottery.csv").decode())}, answers(path)
    odd = [(rows[k], want, *more) for k, (*want, a, b) in said.items() for more in [(a, b)] if want != [rows[k][v] for v in ("verdict", "words", "told")]]
    print(f"{len(said) - len(odd):,} of {len(said):,} answers are equal with delays of a lone edge, {lottery.PINS[0]}")
    count = collections.Counter()
    with multiprocessing.Pool(os.cpu_count(), start) as pool:
        for row, want, pairs, heard, what, moved, plays in pool.imap_unordered(aside, odd):
            count["none" if not what else what.split()[0] if what.startswith(("any", "for our chip")) else "seen"] += 1
            print(*key(row), "| board", *want, "| simulation", row["verdict"], row["words"], row["told"], "|", pairs, f"clocks with an edge on both pins, {heard} changes recorded,",
                  f"equal in play {plays} with another delay for {moved} edges, {what}" if what else f"not equal in {plays} plays", flush=True)
    print(f"edges which moved on this board explain {count['seen']} of {len(odd)}, edges which our chip and our recorder heard apart {count['for']} more,",
          f"any other crowded edges {count['any']} more, and {count['none']} stay without a cause")
    return int(count["none"] > 0)


def align():
    """words on our chip's tape until a first change 100 clocks after our levels begin"""
    start()
    holds = [(lottery.FIRST + 100, 15)] + [(100, 15 * (i % 2)) for i in range(8)]
    case = lottery.Case({}, None, [0, 1, 2, 3], b"".join((hold << 4 | level).to_bytes(3, "big") for hold, level in holds), lottery.FIRST + 900, "")
    board.play(case, "11/11")
    board.b.stop()
    print("tape", *(f"{w or 0:x}" for w in board.b.read(0x200, 12)))


def fits(n):
    """levels on pins 40 to 43 against our player, for n devices of each protocol"""
    start()
    rows, bad = lottery.rows(checks.asset("lottery.csv").decode()), 0
    for kind in dict.fromkeys(r["kind"] for r in rows):
        mine = sorted((r for r in rows if r["kind"] == kind and r["ms"]), key=lambda r: r["answer"] == before()[key(r)]["answer"])
        for row in mine[:n] + mine[-n:]:
            case = lottery.made([row])[0]
            for pins in ("01/01", "11/11"):
                try:
                    print(*key(row), pins, aligned(case, pins), len(case.entries) // 3, flush=True)
                except AssertionError as e:
                    bad += 1
                    print("apart", *e.args[0], flush=True)
    return int(bad > 0)


def look(n):
    """some cases with a few of their clocks, to set those of lottery.py"""
    start()
    for some in lottery.turns(lottery.rows(open(CASES).read()), random.Random(5))[0][:n]:
        case = lottery.made([row | {"ms": ""} for row in some[:1]])[0]
        words = board.play(case, stop=1)
        print(case.row["kind"], case.row["seed"], case.clocks, words[:2], lottery.answer(case, words), flush=True)


if __name__ == "__main__":
    what, *more = sys.argv[1:]
    if what == "look":
        look(int(more[0]))
    elif what == "align":
        align()
    elif what == "fits":
        sys.exit(fits(int(more[0])))
    elif what == "check":
        sys.exit(whole(int(more[0]), int(more[1]), more[2] if more[2:] else lottery.PINS[0]))
    elif what == "again":
        sys.exit(again(more[0]))
    elif what == "beside":
        beside(more[0])
    elif what == "crowd":
        sys.exit(crowd(more[0]))
    elif what == "table":
        table(more[0], more[1:])
    elif what == "why":
        sys.exit(why(more[0], more[1], more[2:]))
    elif what == "pins":
        play(others, lottery.rows(checks.asset("lottery.csv").decode()), int(more[0]), int(more[1]), more[2])
    elif what == "base":
        play(first, lottery.rows(open(CASES).read()), int(more[0]), int(more[1]), more[2])
    else:
        play(every, lottery.rows(open(CASES).read()), int(what), int(more[0]), more[1])
