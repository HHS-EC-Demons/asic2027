# SPDX-License-Identifier: Apache-2.0
"""shows wires around each word a program for a known protocol missed

python3 signals/look.py dumps sigrok-test --only sla24c02-s-3_powerup
python3 signals/look.py dumps sigrok-test --only init_wait_fault --program programs/nine.s
python3 signals/look.py dumps sigrok-test --only ad5258_read_once --start      # first edges of a recording
"""

import argparse
import collections
import concurrent.futures
import difflib
import json
import pathlib

import numpy

import choose
import judge
import known
import records
import replay


def edges(levels, rate, a, b, wires, most):
    """changes from sample a to b, first as levels of a program's wires with microseconds since a last change"""
    a, b = max(0, a), min(len(levels), b)
    if a >= b:
        return "outside of this recording"
    some = sum((levels[a:b] >> w & 1) << i for i, w in enumerate(wires))
    at = numpy.flatnonzero(some[1:] != some[:-1]) + 1
    gaps = numpy.diff(numpy.concatenate([[0], at]))
    more = f" and {len(at) - most} more" if len(at) > most else ""
    if len(wires) == 1:
        return f"{a / rate * 1e3:.4f} ms, level {some[0]}, samples of {1e6 / rate:.4g} us in each pulse " + " ".join(map(str, gaps[:most])) + more
    return f"{a / rate * 1e3:.4f} ms {some[0]:0{len(wires)}b}, " + " ".join(f"{g * 1e6 / rate:.4g}:{some[i]:0{len(wires)}b}" for g, i in list(zip(gaps, at))[:most]) + more


def told(play, words):
    """which of our words completed each message"""
    if len(words) > 6000:
        n = max(1, len(play.read(words)))
        return [min(len(words) - 1, (i + 1) * len(words) // n - 1) for i in range(n)]
    out = []
    for k in range(len(words)):
        out += [k] * (len(play.read(words[:k + 1])) - len(out))
    return out


def differ(want, got):
    """places where two lists differ, by index if both are equally long, since a search in long lists takes hours"""
    if len(want) == len(got):
        return [("replace", i, i + 1, i, i + 1) for i, (a, b) in enumerate(zip(want, got)) if a != b]
    return [o for o in difflib.SequenceMatcher(None, want, got, autojunk=False).get_opcodes() if o[0] != "equal"]


def safe(job):
    try:
        return named(*job)
    except Exception as e:
        return f"== {job[1].path} {type(e).__name__} {e}"


def named(args, case):
    """text about words a program for all nine names missed after a name, with wires around each gap"""
    kept, compare, play = {}, judge.compare, replay.play

    def spy(*a):
        kept["words"] = play(*a)
        return kept["words"]

    def split(want, got):
        kept["want"], kept["got"] = want, got
        return compare(want, got)
    judge.compare, replay.play = split, spy
    out = replay.one(args, case)
    judge.compare, replay.play = compare, play
    if "want" not in kept:
        return f"== {case.path} {out}"
    want, got, words = kept["want"], kept["got"], kept["words"][0]
    say = [" ".join(["==", case.path] + [f"{k} {out[k]}" for k in "truth answer ms sent got missing early wrong extra".split()])]
    if out["missing"] == out["early"] and not out["wrong"] and not out["extra"]:
        return say[0]
    record = records.Record(pathlib.Path(args.files[0], case.path))
    levels = record.window(list(case.wires.values()), replay.BEFORE, args.after)
    each = max(1, len(got)) / max(1, len(words) - 2)             # swd tells a request too
    for op, a, b, c, d in differ([f"{w}" for w in want], [f"{w}" for w in got])[:args.most]:
        ours = words[min(len(words) - 1, 2 + int(c / each))][0] / replay.CLK * 1e3
        say.append(f"{op} {a} {b} ours {c} {d} told at {ours:.4f} ms, sigrok {want[max(0, a - 3):b + 3][:12]} ours {got[max(0, c - 3):d + 3][:12]}")
        say.append(f"   {b - a} words of sigrok, most often {collections.Counter(map(str, want[a:b])).most_common(4)}")
        begin, end = (getattr(want[i], "at", None) if i < len(want) else None for i in (a, max(a, b - 1)))
        if begin is not None:
            say.append(f"   {list(case.wires)} " + edges(levels, record.rate, begin - args.back * 40, (end or begin) + 40, range(len(case.wires)), args.edges))
    return "\n".join(say)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs=2)
    p.add_argument("--only", nargs="+", required=True)
    p.add_argument("--theirs")
    p.add_argument("--play", default=str(replay.HERE / "obj" / "play"))
    p.add_argument("--kept", default=str(replay.HERE / "obj" / "kept"))
    p.add_argument("--after", type=float, default=2.0)
    p.add_argument("--rest", type=float, default=0.1)
    p.add_argument("--most", type=int, default=3)
    p.add_argument("--edges", type=int, default=90)
    p.add_argument("--all", action="store_true", help="shows all messages of both too")
    p.add_argument("--back", type=int, default=1, help="messages shown before a missed one")
    p.add_argument("--program", help="a program for all nine names, whose missing words after a name are of interest")
    p.add_argument("--start", action="store_true", help="shows how a recording begins")
    args = p.parse_args()
    if args.start:
        for case in choose.cases(*args.files):
            if case.decoder in choose.KINDS and any(o in case.path for o in args.only):
                record = records.Record(pathlib.Path(args.files[0], case.path))
                levels = record.window(list(case.wires.values()), replay.BEFORE, args.after)
                print("==", case.path, list(case.wires), edges(levels, record.rate, 0, len(levels), range(len(case.wires)), args.edges))
        return
    if args.program:
        args.reader, args.seed, args.damage, args.look = "nine", "1", "none", False
        chosen = [c for c in choose.cases(*args.files) if c.decoder in choose.KINDS and any(o in c.path for o in args.only)]
        with concurrent.futures.ProcessPoolExecutor() as pool:
            for text in pool.map(safe, [(args, c) for c in chosen]):
                print(text, flush=True)
        return
    chosen = [c for c in choose.cases(*args.files, known.LISTEN) if c.decoder in known.LISTEN]
    theirs = json.loads(pathlib.Path(args.theirs).read_text()) if args.theirs else {}
    args.shared = set(known.shared(theirs))
    chosen += known.also(args.files[0], theirs, {(c.decoder, c.path) for c in chosen})
    for case in chosen:
        if not any(o in case.path for o in args.only):
            continue
        record = records.Record(pathlib.Path(args.files[0], case.path))
        if not record.rate:
            continue
        at = {role: i for i, role in enumerate(case.wires)}
        levels = record.window(list(case.wires.values()), replay.BEFORE, args.after * known.LONGER.get(case.decoder, 1 if case.decoder in choose.KINDS else 3))
        real = replay.play

        def spy(*a):
            spy.words = real(*a)
            return spy.words
        replay.play = spy
        for play in known.LISTEN[case.decoder](case, levels, record.rate, at):
            _, got = known.played(args, play, levels, record.rate, at)
            clocks, words = [c for c, _ in spy.words[0]], [w for _, w in spy.words[0]]
            print("==", case.path, play.program, list(case.wires), len(play.want), "want", len(got), "got", len(words), "words")
            if args.all:
                print("sigrok", play.want, "ours", got, known.quality(case, levels, record.rate, at), sep="\n")
            ends, wires = told(play, words), [at[w] for w in play.pads.values() if not isinstance(w, int)]

            def sample(i):
                """when our chip told message i"""
                return 0 if i < 0 else len(levels) if i >= len(ends) else int((clocks[ends[i]] / known.CLK - play.dark) * play.speed * record.rate)
            for op, a, b, c, d in differ(play.want, got)[:args.most]:
                print(op, a, b, "sigrok", play.want[max(0, a - 1):b + 1][:8], "ours", got[max(0, c - 1):d + 1][:8])
                # a missed one can come before or after its equal neighbour
                print("  ", edges(levels, record.rate, sample(c - args.back), sample(d + (c == d)) + 20, wires, args.edges))
        replay.play = real


if __name__ == "__main__":
    main()
