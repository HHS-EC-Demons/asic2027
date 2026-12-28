#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""opens every source behind field.csv and parts.csv, and lists each number a source does not show

a number which its source spells in words or in parts has a pattern in column shown
"""

import csv
import functools
import os
import re
import subprocess
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def table(name):
    with open(os.path.join(HERE, name), newline="") as f:
        return list(csv.DictReader(f))


@functools.cache
def text(link):
    ask = urllib.request.Request(link, headers={"User-Agent": "curl/8"})
    try:
        with urllib.request.urlopen(ask, timeout=60) as r:
            data = r.read()
    except OSError as e:
        return None, str(e)
    if data[:5] == b"%PDF-":
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sheet.pdf")
            with open(path, "wb") as f:
                f.write(data)
            data = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, check=True).stdout
    return re.sub(r"&nbsp;|\s+", " ", data.decode("utf-8", "replace")), ""


def spellings(number):
    """3 Mbaud may also stand as 3.00, as 3000 or as 3,000,000"""
    for k in (1, 1000, 1_000_000):
        v = round(float(number) * k, 6)
        if v == int(v):
            yield f"{int(v):,}".replace(",", "[, ]?") + r"(\.0+)?"
        else:
            yield re.escape(str(v)) + "0*"


def shown(page, number):
    return any(re.search(rf"(?<![\d.,]){s}(?!\d|\.\d|,\d)", page) for s in spellings(number))


def main():
    designs = {d["design"]: d for d in table("designs.csv")}
    good = bad = 0
    for r in table("field.csv"):
        d = designs[r["design"]]
        page, why = text(f"https://raw.githubusercontent.com/{d['repository']}/{d['commit']}/{r['file']}")
        if r["shown"]:
            lost = [] if page and re.search(r["shown"], page) else [r["shown"]]
        else:
            lost = [n for n in re.findall(r"\d+(?:\.\d+)?", r["number"]) if page is None or not shown(page, n)]
        good, bad = good + (not lost), bad + bool(lost)
        if lost:
            print("not shown", r["benchmark"], r["design"], r["number"], r["file"], lost, why, sep=" | ")
    for r in table("parts.csv"):
        page, why = text(r["link"])
        found = page and re.search(r["shown"], page)
        good, bad = good + bool(found), bad + (not found)
        line = page[max(0, found.start() - 60):found.end() + 60] if found else why
        print("shown" if found else "not shown", r["benchmark"], r["design"], r["number"], line[:180], sep=" | ")
    print(f"{good} numbers shown in their source, {bad} not")


if __name__ == "__main__":
    main()
