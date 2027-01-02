"""settings and results of a trial layout

trial.py set density=58 tree=16 stop=some      changes src/config.json, tree and stop are off without a value
trial.py full harden.log 5000                  ends well if wires want that many tracks too many already
trial.py stuck harden.log 30                   ends well if that many rounds of routing in a row left violations
trial.py show harden.log                       one line of results
"""

import glob
import json
import re
import sys

TREE = {"CTS_CLK_BUFFERS": ["sg13cmos5l_buf_4", "sg13cmos5l_buf_8"], "CTS_ROOT_BUFFER": "sg13cmos5l_buf_8"}


def put(words):
    config = json.load(open("src/config.json"))
    steps = config["meta"]["substituting_steps"]
    for key, value in (word.split("=", 1) for word in words):
        if not value:
            continue
        if key == "density":
            config["PL_TARGET_DENSITY_PCT"] = float(value)
        elif key == "tree":
            config |= TREE | {"CLOCK_MAX_FANOUT": int(value)}
            steps["OpenROAD.CTS"] = "Project.ClockTree"
        elif key == "direct":
            config["CLOCK_GATE_FANOUT"] = int(value)
        elif key == "stop":             # some or all, and flat leaves other clock gates alone
            config["SLOTS_HOLD"] = value.startswith("all")
            config["CLOCK_NEST"] = not value.endswith("flat")
            steps["+Yosys.Synthesis"] = "Project.NestClocks"
        elif key == "apart":            # stop or all, whose registers a placer does not pull together
            config["PLACE_APART"] = "*stop_*" if value == "stop" else "*"
            steps["OpenROAD.GlobalPlacement"] = "Project.PlaceApart"
        elif key == "improve":          # first, last or both placements get shorter wires
            config |= {"IMPROVE_PLACED": value != "last", "IMPROVE_REPAIRED": value != "first"}
            steps["OpenROAD.DetailedPlacement"] = "Project.PlaceShorter"
        else:
            config[key] = json.loads(value)
    json.dump(config, open("src/config.json", "w"), indent=2)


def over(log):
    """tracks too many after each global routing so far, wrapped lines of a log are fine"""
    return [int(n) for n in re.findall(r"^Total\s+\d+\s+\d+\s+[\d.]+%\s+\d+\s*/\s*\d+\s*/\s*(\d+)", open(log).read(), re.M)]


def left(log):
    """violations after each round of detailed routing"""
    return [int(n) for n in re.findall(r"DRT-0199\]\s+Number of violations = (\d+)", open(log).read())]


def show(log):
    text = open(log).read()
    last = {name: found[-1] for name, found in {
        "wires_um": re.findall(r"Total wirelength: (\d+)", text),
        "cells": re.findall(r"^  Total\s+(\d+)\s", text, re.M),
        "area": re.findall(r"^  Total\s+\d+\s+([\d.]+)", text, re.M),
        "clock_buffers": re.findall(r"^  Clock buffer\s+(\d+)", text, re.M),
        "repair_buffers": re.findall(r"^  Timing Repair Buffer\s+(\d+)", text, re.M)}.items() if found}
    hold = [int(n) for n in re.findall(r"Inserted (\d+) hold buffers", text)]
    print("RESULT over", over(log), *(f"{k} {v}" for k, v in last.items()), "hold_buffers", hold, "violations", left(log))


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "set":
        put(rest)
    elif what == "full":
        sys.exit(max(over(rest[0]), default=0) < int(rest[1]))
    elif what == "stuck":
        late = left(rest[0])[-int(rest[1]):]
        sys.exit(len(late) < int(rest[1]) or not all(late))
    else:
        show(*rest)
