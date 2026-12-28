# SPDX-License-Identifier: Apache-2.0
"""shows wires around each word a program for a known protocol missed

python3 signals/look.py dumps sigrok-test --only sla24c02-s-3_powerup
"""

import argparse
import difflib
import json
import pathlib

import numpy

import choose
import known
import records
import replay


def edges(levels, rate, a, b, wires, most=90):
    """changes from sample a to b, as microseconds since a last one with all levels after"""
    a, b = max(0, a), min(len(levels), b)
    at = a + numpy.flatnonzero(levels[a + 1:b] != levels[a:b - 1]) + 1
    gaps = numpy.diff(numpy.concatenate([[a], at])) * 1e6 / rate
    return f"{a / rate * 1e3:.4f} ms {levels[a] & (1 << wires) - 1:0{wires}b}, " + " ".join(
        f"{g:.4g}:{levels[i] & (1 << wires) - 1:0{wires}b}" for g, i in list(zip(gaps, at))[:most]) + (f" and {len(at) - most} more" if len(at) > most else "")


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
    args = p.parse_args()
    chosen = [c for c in choose.cases(*args.files, known.LISTEN) if c.decoder in known.LISTEN]
    theirs = json.loads(pathlib.Path(args.theirs).read_text()) if args.theirs else {}
    args.shared = set(known.shared(theirs))
    chosen += known.also(args.files[0], theirs, {(c.decoder, c.path) for c in chosen})
    for case in chosen:
        if not any(o in case.path for o in args.only):
            continue
        record = records.Record(pathlib.Path(args.files[0], case.path))
        at = {role: i for i, role in enumerate(case.wires)}
        levels = record.window(list(case.wires.values()), replay.BEFORE, args.after * known.LONGER.get(case.decoder, 1 if case.decoder in choose.KINDS else 3))
        real = replay.play

        def spy(*a):
            spy.words = real(*a)
            return spy.words
        replay.play = spy
        for play in known.LISTEN[case.decoder](case, levels, record.rate, at):
            _, got = known.played(args, play, levels, record.rate, at)
            moments = [c for c, _ in spy.words[0]]
            print("==", case.path, play.program, list(case.wires), len(play.want), "want", len(got), "got", len(moments), "words")
            for op, a, b, c, d in [o for o in difflib.SequenceMatcher(None, play.want, got, autojunk=False).get_opcodes() if o[0] != "equal"][:args.most]:
                share = len(moments) / max(1, len(got))         # words of a chip for each word told
                near = [int((moments[min(len(moments) - 1, max(0, int(k * share)))] / known.CLK - play.dark) * play.speed * record.rate) for k in (c - 1, d + 1)]
                print(op, a, b, "sigrok", play.want[max(0, a - 1):b + 1][:8], "ours", got[max(0, c - 1):d + 1][:8])
                print("  ", edges(levels, record.rate, near[0] - int(record.rate * 2e-3 * (c < 1)), near[1] + 20, len(at)))
        replay.play = real


if __name__ == "__main__":
    main()
