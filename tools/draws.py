#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tells how long before each public draw GitHub got our rules, from its public record of pushes, without a login"""

import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone

REPO = "HHS-EC-Demons/asic2027"
FIRST, PERIOD = 1692803367, 3   # second of round 1 of drand quicknet, and seconds between two rounds
DRAWS = [                       # round, branch and commit of a push, file with these rules
    (35220987, "invented", "65e3b0a932263d0dbbd6248eb6cec1aaeeec0610", "docs/invented.md"),
    (35237512, "real", "50f5882570f99af872570bf4cdc4387f3440cb08", "docs/signals.md"),
    (35269012, "mates", "70eca88ed1d70d1cfd08adf83192d14e135b1a98", "docs/board.md"),
    (35269012, "mates", "c882d44629f16c7dad347259cb2ca36276b9e122", "docs/board.md"),
    (35286112, "invented", "a7b95a93040b7de39d44f9d254c63bbcc7733c01", "docs/invented.md"),
    (35290012, "turned", "7b72575d3d2e67bbef4b9ddd51d9a5737f3c2b25", "docs/signals.md"),
    (35291212, "learn", "e837f195e9d99274bdc19a87860eb38780cd6bef", "docs/learn.md"),
    (35309812, "ears", "832563bd6fec6233866fd54a3a2d9e832f23d74b", "docs/board.md"),
    (35368012, "link", "b6986c9e42321897ae73a45760b2d326c8ac4c36", "docs/signals.md"),
]


def get(url):
    with urllib.request.urlopen(url, timeout=30) as page:
        return page.read().decode(), page.headers.get("Link", "")


def pushed(branch, commit):
    """when GitHub got this commit as a new head of this branch"""
    url = f"https://api.github.com/repos/{REPO}/activity?ref=refs/heads/{branch}&per_page=100"
    while url:
        text, links = get(url)
        for push in json.loads(text):
            if push["after"] == commit:
                return datetime.strptime(push["timestamp"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        url = (re.search(r'<([^>]+)>; rel="next"', links) or [None, None])[1]
    raise SystemExit(f"GitHub has no push of {commit} to {branch}")


def main():
    print("| Round | Rules | Pushed, UTC | Drawn, UTC | Time between |\n|---|---|---|---|---|")
    for number, branch, commit, file in DRAWS:
        assert str(number) in get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{file}")[0], f"{file} does not name round {number}"
        came, drawn = pushed(branch, commit), datetime.fromtimestamp(FIRST + (number - 1) * PERIOD, timezone.utc)
        assert came < drawn, f"rules of round {number} came {came - drawn} late"
        day = lambda t: f"{t:%B} {t.day}, {t:%H:%M:%S}"
        print(f"| {number} | [{commit[:8]}](https://github.com/{REPO}/blob/{commit}/{file}) | {day(came)} | {day(drawn)} | {timedelta(seconds=round((drawn - came).total_seconds()))} |")


main()
