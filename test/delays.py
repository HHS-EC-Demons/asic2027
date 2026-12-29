# SPDX-License-Identifier: Apache-2.0
"""gives finished gates delays of their layout in words which Icarus reads

python3 delays.py layout.sdf gate_level_netlist.v cells.v memories.v            # late delays
python3 delays.py layout.sdf gate_level_netlist.v cells.v memories.v --early    # early ones

writes delays.sdf for $sdf_annotate, and timed.v with cells, memories and gates, whose names match this file
"""

import argparse
import collections
import re

WIRE = re.compile(r"\(INTERCONNECT (\S+) (\S+) (.*)\)$")
PATH = re.compile(r"\(IOPATH (\((?:pos|neg)edge \S+\)|\S+) (\S+) (.*)\)$")
TIMES = re.compile(r"\(([-+.:\d]*)\)")
MEMORY = "RM_IHPSG13"
FILLER = re.compile(r"^\s*\w+_(?:fill|decap)\w* \S+ *\([^;]*\);\n", re.M)       # cells without a signal


def plain(name):
    """a name of letters and digits only"""
    return re.sub(r"\W", "_", re.sub(r"\\(.)", r"\1", name))


def pin(path):
    """instance and pin of an escaped path, where our own pads have no instance"""
    inst, port = re.fullmatch(r"(?:(.*)(?<!\\)\.)?([^.]+)", path).groups()
    return inst and plain(inst), port


def read(lines, pick):
    """delays of wires between two pins, and of paths through each cell, with a rise and a fall each"""
    wires, cells, kind, inst, below = {}, collections.defaultdict(dict), "", "", 0

    def times(text):
        nonlocal below
        out = []
        for t in TIMES.findall(text):
            v = pick([float(x) for x in t.split(":") if x], default=None)
            below += v is not None and v < 0
            out.append(v and max(v, 0.0))
        return out

    for line in lines:
        line = line.strip()
        if m := re.match(r'\(CELLTYPE "(.*)"\)', line):
            kind = m[1]
        elif m := re.match(r"\(INSTANCE ?(\S*)\)", line):
            inst = plain(m[1])
        elif m := WIRE.match(line):
            wires[pin(m[1]), pin(m[2])] = times(m[3])
        elif m := PATH.match(line.replace(")))", "))") if line.endswith(")))") else line):
            # a cell with several delays between two pins keeps its worst, since Icarus knows no conditions
            key, new = (m[1], m[2]), times(m[3])
            old = cells[inst, kind].get(key, new)
            cells[inst, kind][key] = [pick([t for t in both if t is not None], default=None) for both in zip(old, new)]
    return wires, cells, below


def text(times):
    return " ".join("()" if t is None else f"({t:.3f})" for t in times)


def name(at):
    return ".".join(filter(None, at))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sdf")
    p.add_argument("gates")
    p.add_argument("models", nargs="+", help="cells and memories")
    p.add_argument("--early", action="store_true", help="earliest delays in place of latest")
    args = p.parse_args()
    pick = min if args.early else max
    wires, cells, below = read(open(args.sdf), pick)

    gates = re.sub(r"^(\s*\w+ )(\\\S+)( +\()", lambda m: m[1] + plain(m[2]) + m[3], open(args.gates).read(), flags=re.M)
    gates = FILLER.sub("", gates)
    top = re.search(r"^module (\w+)", gates, re.M)[1]
    there = {m[2]: m[1] for m in re.finditer(r"^\s*(\w+) (\w+) *\(", gates, re.M) if m[1] != "module"}
    lost = [w for w in wires if any(i and i not in there for i, _ in w)]
    slow = {w: t for w, t in wires.items() if w not in lost and any(t)}
    memory = [t for (_, kind), paths in cells.items() if kind.startswith(MEMORY) for ts in paths.values() for t in ts if t]

    with open("delays.sdf", "w") as f:
        print('(DELAYFILE\n(SDFVERSION "3.0")\n(DIVIDER .)\n(TIMESCALE 1ns)', file=f)
        print(f'(CELL\n(CELLTYPE "{top}")\n(INSTANCE)\n(DELAY\n(ABSOLUTE', file=f)
        for (a, b), t in slow.items():
            print(f"(INTERCONNECT {name(a)} {name(b)} {text(t)})", file=f)
        print(")\n)\n)", file=f)
        for (inst, kind), paths in cells.items():
            if inst in there and not kind.startswith(MEMORY):
                print(f'(CELL\n(CELLTYPE "{kind}")\n(INSTANCE {inst})\n(DELAY\n(ABSOLUTE', file=f)
                for (a, b), t in paths.items():
                    print(f"(IOPATH {a} {b} {text(t)})", file=f)
                print(")\n)\n)", file=f)
        print(")", file=f)
    with open("timed.v", "w") as f:
        print("`define SYNTHESIS", file=f)      # a memory looks at its settings before our wires are awake
        for file in args.models:
            model = open(file).read().replace("1ns/10ps", "1ns/1ps")
            f.write(re.sub(r"assign +A_DOUT *= *dr_r", f"assign #{pick(memory, default=0):.3f} A_DOUT = dr_r", model) + "\n")
        f.write("`undef SYNTHESIS\n`timescale 1ns/1ps\n" + gates)

    paths = [t for ps in cells.values() for ts in ps.values() for t in ts if t is not None]
    print(f"DELAYS {'early' if args.early else 'late'}, {len(there)} gates, {len(cells)} with {len(paths)} delays of {min(paths):.3f} to {max(paths):.3f} ns, "
          f"{len(wires)} wires of up to {max(t for ts in wires.values() for t in ts if t is not None):.3f} ns of which {len(slow)} have a delay, "
          f"memories answer after {pick(memory, default=0):.3f} ns, {below} delays below 0 set to 0, {len(lost)} wires at gates which are not there")


if __name__ == "__main__":
    main()
