# SPDX-License-Identifier: Apache-2.0
"""prints each total of docs/signals.md from csv files behind this page, so tools/claims.py can compare both

python3 signals/totals.py docs/signals
"""

import collections
import csv
import pathlib
import sys

KINDS = "uart spi i2c usb jtag swd ps2 can".split()
# same cases by two versions of nine.s
PAIRS = (("fourth", "nine_third", "nine_fourth", ("path", "decoder")), ("fresh", "fresh_played", "fresh_again", ("repository", "path", "decoder", "wires")),
         ("lottery", "blind_lottery", "blind_lottery_fourth", ("kind", "seed", "start", "free")),
         ("own tests", "others_third_again", "others_fourth", ("case",)),
         ("fifth", "nine_fourth", "nine_fifth", ("path", "decoder")), ("fresh fifth", "fresh_again", "fresh_fifth", ("repository", "path", "decoder", "wires")),
         ("earlier fifth", "blind_fourth", "blind_fifth", ("kind", "seed", "start", "free")),
         ("lottery fifth", "blind_lottery_fourth", "blind_lottery_fifth", ("kind", "seed", "start", "free")),
         ("pairs fifth", "pairs_fourth", "pairs_fifth", ("kind", "seed", "start", "free")),
         ("second fifth", "second_lottery", "second_lottery_fifth", ("kind", "seed", "start", "free")),
         ("own tests fifth", "others_fourth", "others_fifth", ("case",)))
LATER = "a rate outside our list"       # cause of a missing name in round one for rates which nine.s learned later


def rows(name):
    file = pathlib.Path(sys.argv[1], name)
    return list(csv.DictReader(open(file))) if file.exists() else []


def ends(rs):
    n = collections.Counter(r["verdict"] for r in rs)
    return n["right"], n["wrong"], n["undecided"]


def right(r):
    if "verdict" in r:
        return r["verdict"] == "right"
    return bool(r["answer"]) and r["answer"].split()[0] == r["want"]


def flat(answer):
    return answer.replace(" turned", "")


def tell(name, *numbers):
    print("TOTAL", name, *numbers)


def main():
    first = rows("nine_first.csv")
    later = {(r["path"], r["decoder"]) for r in first if r["cause"] == LATER}
    full = {(r["path"], r["decoder"]) for name in ("first", "second") for r in rows(f"nine_{name}.csv") if r["enough"] == "yes"}
    for name in ("first", "second", "third", "fourth", "fifth"):
        rs = rows(f"nine_{name}.csv")
        if not rs:
            continue
        ours = [r for r in rs if not r["group"] and (r["row"] in KINDS or (r["path"], r["decoder"]) in later)]
        held = [r for r in ours if (r["path"], r["decoder"]) in full]
        rest = [r for r in rs if not r["group"] and r["row"] == "other protocols"]
        slow = [r for r in rs if r["group"] == "slow"]
        good = [r for r in ours if r["verdict"] == "right"]
        whole = sum(int(r["sent"] or 0) > 0 and not any(int(r[c] or 0) for c in ("missing", "wrong", "extra")) for r in good)
        tell(f"{name} named", len(ours), *ends(ours))
        tell(f"{name} enough", len(held), ends(held)[0])
        tell(f"{name} whole", len(good), whole)
        tell(f"{name} other", len(rest), *ends(rest))
        tell(f"{name} slow", len(slow), *ends(slow))
    for name, old, new, keys in PAIRS:
        good = {tuple(r[k] for k in keys): right(r) for r in rows(old + ".csv")}
        now = [(good.get(tuple(r[k] for k in keys)), right(r)) for r in rows(new + ".csv")]
        if now:
            tell(f"{name} won and lost", now.count((False, True)), now.count((True, False)))
    was = {(r["decoder"], r["path"]): r for r in rows("known_first.csv")}
    rs = [r for r in rows("known.csv") if not r["group"]]
    fine = [r for r in rs if not int(r["missing"] or 0) and not int(r["wrong"] or 0)]
    old = [was[k] for r in rs if (k := (r["decoder"], r["path"])) in was]
    tell("known now", len(rs), len(fine))
    tell("known at first", len(rs), sum(not r["group"] and not int(r["missing"] or 0) and not int(r["wrong"] or 0) for r in old))
    tell("known messages", *(sum(int(r[k] or 0) for r in rs) for k in ("missing", "messages", "wrong")))
    for name in ("made", "made_third", "blind", "blind_lottery", "blind_fourth", "blind_lottery_fourth", "pairs_third", "pairs_fourth", "second_lottery", "third_lottery",
                 "blind_fifth", "blind_lottery_fifth", "pairs_fifth", "second_lottery_fifth"):
        rs = rows(name + ".csv")
        if rs:
            tell(name, len(rs), *ends(rs))
            tell(f"{name} upside down", sum(r["verdict"] == "wrong" and flat(r["answer"]) == flat(r["truth"]) for r in rs))
            tell(f"{name} whole", *(sum(r["text"] == t for r in rs) for t in ("whole", "broken", "stopped")))
            tell(f"{name} from a first word", sum(r["text"] == "whole" and r["start"] == "rest" and not int(r["since"] or 0) for r in rs))
    for name in ("fresh_played", "fresh_again", "fresh_fifth"):
        rs = rows(name + ".csv")
        for what, mine in (("ours", [r for r in rs if not r["group"] and r["row"] != "other protocols"]),
                           ("other", [r for r in rs if not r["group"] and r["row"] == "other protocols"]), ("slow", [r for r in rs if r["group"] == "slow"])):
            if mine:
                tell(f"{name} {what}", len(mine), *ends(mine))
    for name in ("others", "others_third", "others_third_again", "others_fourth", "others_fifth"):
        for group in dict.fromkeys(r["group"] for r in rows(name + ".csv") if r["group"] not in ("no traffic", "left out")):
            mine = [r for r in rows(name + ".csv") if r["group"] == group]
            given = [r["answer"].split()[0] == r["want"] for r in mine if r["answer"]]
            tell(f"{name} {group}", len({r["case"].split()[0] for r in mine}), len(mine), sum(given), len(given) - sum(given), len(mine) - len(given))
    by = collections.defaultdict(list)
    for r in rows("damage.csv"):
        if not r["group"] and (r["row"] in KINDS or (r["path"], r["decoder"]) in later):
            by[r["damage"]].append(r)
    for name, rs in by.items():
        tell(f"damage {name}", len(rs), *ends(rs))


if __name__ == "__main__":
    main()
