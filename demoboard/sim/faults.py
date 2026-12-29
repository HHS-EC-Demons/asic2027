#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""plants a fault into a simulated board or chip, and our first failing check has to be one which looks at this part"""

import pathlib
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BOARD = {       # faults of world.cpp, pins by number of an RP2350
    "dead": ("our design cannot be selected", "no tt_um_hhs_asic2027 in this chip's list of designs"),
    "low:36": ("uo3 stays low", "pins"),
    "high:33": ("uo0 stays high", "pins"),
    "loose:30": ("uio5 has no driver", "pins"),
    "low:19": ("ui2 stays low", "pins"),
    "switch:3": ("a switch for ui3 is on", "pins"),
    "switch:6": ("a switch for ui6 is on", "ui_in6 held or joined"),
}
SOURCE = {      # one place of our Verilog, before and after
    "data bit": ("core.v", ".din (x_mem ? x_a : h_wdata),", ".din ((x_mem ? x_a : h_wdata) & 16'hfeff),", "memory"),
    "data address": ("core.v", ".addr(x_mem ? xa : ha),", ".addr((x_mem ? xa : ha) & 9'h1f7),", "memory"),
    "program bit": ("mem.v", ".A_DIN      ({din, din}),", ".A_DIN      ({din, din & 16'hffef}),", "memory"),
    "tape bit": ("tape.v", ".din (rec ? {lv_n, dt_c} : h_wdata),",
                 ".din ((rec ? {lv_n, dt_c} : h_wdata) | 16'h0040),", "memory"),
    "slot 9 stays": ("core.v", ".refute  (refute),", ".refute  (refute & ~14'h0200),", "race"),
    "a stop of slot 13": ("core.v", ".stop    (h_stop ? h_wdata[N-1:0] : {N{1'b0}}),",
                          ".stop    (h_stop ? h_wdata[N-1:0] & 14'h1fff : {N{1'b0}}),", "stops"),
    "a carry": ("alu.v", "4'd1: r = a + b;", "4'd1: r = {a[15:8] + b[15:8], a[7:0] + b[7:0]};", "sums"),
    "a level sent": ("thread.v", "3'd1: lvl = m_nrzi ? (line ^ ~tx_bit) : tx_bit;",
                     "3'd1: lvl = m_nrzi ? (line ^ tx_bit) : tx_bit;", "talk"),
    "tape level": ("tape.v", "tl <= e[15:12];", "tl <= e[15:12] ^ 4'b0001;", "pairs"),
}


def run(board, what, *faults):
    done = subprocess.run([str(HERE / "run.sh"), board, what, *faults], capture_output=True, text=True)
    return done.stdout


def on_board(fault):
    text, want = BOARD[fault]
    said = run("board", "stop", fault)
    first = re.search(r"^(\w+) +failed|^stopped, (.*?),", said, re.M)
    got = first and (first[1] or first[2])
    return got == want, f"{text}, first failed {got}, wanted {want}", said


def in_source(name):
    file, old, new, want = SOURCE[name]
    folder = ROOT / "demoboard/build" / name.replace(" ", "_")
    shutil.copytree(ROOT / "src", folder, dirs_exist_ok=True)
    text = (folder / file).read_text()
    assert text.count(old) == 1, f"{name} has {text.count(old)} places in {file}"
    (folder / file).write_text(text.replace(old, new))
    board = folder.name + "_board"
    subprocess.run([str(HERE / "build.sh"), str(folder.relative_to(ROOT)), board], check=True, capture_output=True)
    said = run(board, "stop")
    first = re.search(r"^(\w+) +failed", said, re.M)
    return bool(first) and first[1] == want, f"{name}, first failed {first and first[1]}, wanted {want}", said


def slow(limit):
    said = run("board", "84", f"slow:{limit}")
    got = re.search(r"sweep gave (\d+)", said)
    return bool(got) and int(got[1]) == limit, f"wrong bits above {limit} MHz, sweep gave {got and got[1]} MHz", said


def main():
    tasks = [(on_board, f) for f in BOARD] + [(slow, 72)] + [(in_source, f) for f in SOURCE]
    with ThreadPoolExecutor(4) as pool:
        ends = list(pool.map(lambda t: t[0](t[1]), tasks))
    for ok, text, said in ends:
        print("FAULT", "found, " if ok else "MISSED,", text)
        if not ok:
            print(said)
    found = sum(ok for ok, _, _ in ends)
    print(f"{found} of {len(ends)} faults found by a check which looks at this part")
    return found != len(ends)


if __name__ == "__main__":
    sys.exit(main())
