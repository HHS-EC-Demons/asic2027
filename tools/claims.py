#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""compares numbers in our docs with logs which gave them, of GitHub runs or of a real board, needs gh with any login

python3 tools/claims.py                    # every line of docs/claims.csv
python3 tools/claims.py docs/claims.csv flash    # only lines which hold this word

A line names a file, a text in this file, a run, its tasks and how to read their logs. A number from
a run has to be in this text, rounded to as many digits as our text shows. In place of a run a line may
name raw logs beside our docs with spaces between, and these have no tasks.
  find    groups of a pattern, from each log line it matches
  sum     groups of a pattern, added up over all log lines
  count   log lines which match a pattern
  passed  tasks which ended well
"""
import collections
import concurrent.futures
import csv
import functools
import json
import pathlib
import re
import subprocess
import sys
import threading
import time

REPO = "HHS-EC-Demons/asic2027"
ONE = collections.defaultdict(threading.Lock)       # so many lines about one log load it once


def ask(path):
    with ONE[path]:
        return load(path)


@functools.lru_cache(None)
def load(path, tries=4):
    """a page or log of GitHub, and again after a moment if a network fails"""
    for n in range(tries):
        ran = subprocess.run(["gh", "api", f"repos/{REPO}/actions/{path}"], capture_output=True, text=True)
        if not ran.returncode:
            return ran.stdout
        if "HTTP 4" in ran.stderr:          # GitHub answered, and a next try gives no other answer
            break
        time.sleep(2 * n + 1)
    raise RuntimeError(f"GitHub has no {path}, {ran.stderr.strip()[:120]}")


def tasks(run):
    n = json.loads(ask(f"runs/{run}/jobs?per_page=1"))["total_count"]
    pages = [json.loads(ask(f"runs/{run}/jobs?per_page=100&page={1 + i // 100}")) for i in range(0, n, 100)]
    return [t for page in pages for t in page["jobs"] if t["conclusion"] != "skipped"]


def lines(claim, folder):
    if not claim["run"].isdigit():
        return [x for name in claim["run"].split() for x in (folder / name).read_text().splitlines()]
    mine = [t for t in tasks(claim["run"]) if re.search(claim["tasks"], t["name"])]
    return [x.split(" ", 1)[-1] for t in mine for x in ask(f"jobs/{t['id']}/logs").splitlines()]    # after its time


def told(claim, folder):
    """numbers a log gives for one claim"""
    if claim["how"] == "passed":
        return [sum(t["conclusion"] == "success" for t in tasks(claim["run"]) if re.search(claim["tasks"], t["name"]))]
    found = [m for x in lines(claim, folder) if (m := re.search(claim["pattern"], x))]
    if claim["how"] == "count":
        return [len(found)]
    rows = [[float(g.replace(",", "")) for g in m.groups()] for m in found]
    if claim["how"] == "sum":
        return [sum(column) for column in zip(*rows)]
    return [x for row in rows for x in row]


def holds(text, number):
    """true if a text shows this number, rounded to its own digits"""
    shown = [x.replace(",", "") for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
    return any(round(number, len(x.partition(".")[2])) == float(x) for x in shown)


def judge(claim, folder):
    if claim["text"] not in " ".join((folder / claim["file"]).read_text().split()):
        return "BAD", "our file does not hold this text"
    try:
        numbers = [x * float(claim["times"] or 1) for x in told(claim, folder)]
    except (RuntimeError, OSError) as e:
        return "GONE", str(e)       # GitHub keeps logs for 90 days
    said = " ".join(dict.fromkeys(f"{x:g}" if x != int(x) else str(int(x)) for x in numbers))
    log = f"{'run ' * claim['run'].isdigit()}{claim['run']}"
    if not numbers or not all(holds(claim["text"], x) for x in numbers):
        return "BAD", f"{log} gives {said or 'nothing'}"
    return "ok", f"{log} gives {said}"


def main():
    file = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "docs/claims.csv")
    word = sys.argv[2] if len(sys.argv) > 2 else ""
    claims = [x for x in csv.DictReader(open(file)) if word in " ".join(x.values())]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        ends = list(pool.map(lambda x: judge(x, file.parent), claims))
    for claim, (end, why) in zip(claims, ends):
        print(f"{end:4s} {claim['file']}, {claim['text'][:100]}, {why}")
    good = sum(end == "ok" for end, _ in ends)
    print(f"{good} of {len(claims)} texts agree with their runs")
    sys.exit(good < len(claims))


if __name__ == "__main__":
    main()
