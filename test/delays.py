# SPDX-License-Identifier: Apache-2.0
"""gives finished gates delays of their layout in words which Icarus reads

python3 delays.py layout.sdf gate_level_netlist.v cells.v memories.v            # late delays
python3 delays.py layout.sdf gate_level_netlist.v cells.v memories.v --early    # early ones

writes delays.sdf for $sdf_annotate, timed.v with cells, memories and gates, whose names match this file,
and pins.csv with all delays from our clock to each output pin added up, so a test can see that none gets lost,
where a pin behind a gate with two inputs has two sums
"""

import argparse
import collections
import re

WIRE = re.compile(r"\(INTERCONNECT (\S+) (\S+) (.*)\)$")
PATH = re.compile(r"\(IOPATH (\((?:pos|neg)edge \S+\)|\S+) (\S+) (.*)\)$")
TIMES = re.compile(r"\(([-+.:\d]*)\)")
MEMORY = "RM_IHPSG13"
SIMPLE = re.compile(r"_(buf|dly|inv|nand|nor|and|or|lgcp|s?df)[^_]*_\d+$")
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


def sums(gates, wires, cells):
    """each output pin with ns from a rising clock edge to its rise and to its fall, by each way from a register"""
    source, sinks, paths = {}, {}, {}
    for (inst, _), ps in cells.items():
        for (a, b), t in ps.items():
            paths.setdefault((inst, b), {})[a.strip("()").split()[-1]] = t
    for kind, inst, pins in re.findall(r"^\s*(\w+) (\w+) *\(([^;]*)\);", gates, re.M):
        for port, net in re.findall(r"\.(\w+) *\(([^()]*)\)", pins):
            if (inst, port) in paths:
                source[net.strip()] = kind, inst, port
            sinks[inst, port] = net.strip()

    def back(net, to, edge):
        """times at which one end of a net gets an edge, 0 for a rise and 1 for a fall"""
        if net == "clk":
            return [wires.get(((None, "clk"), to), (0, 0))[edge]]
        kind, inst, out = source[net]
        cell = SIMPLE.search(kind)
        if not cell:
            raise ValueError(f"{kind} stands before it")
        turns, found = cell[1] in ("inv", "nand", "nor"), []
        for a, t in paths[inst, out].items():
            if a not in ("RESET_B", "SET_B", "GATE"):
                before = back(sinks[inst, a], (inst, a), 0 if a == "CLK" else edge ^ turns)
                found += [b + t[edge] + wires.get(((inst, out), to), (0, 0))[edge] for b in before]
        return found

    for port in [f"{bus}[{i}]" for bus in ("uo_out", "uio_out", "uio_oe") for i in range(8)]:
        try:
            yield port, back(port, (None, port), 0), back(port, (None, port), 1)
        except (KeyError, ValueError, TypeError) as e:
            print(f"no sum for {port}, {type(e).__name__} {e}")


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

    with open("pins.csv", "w") as f:
        for port, rise, fall in sums(gates, wires, cells):
            print(port, *(" ".join(f"{t:.3f}" for t in ts) for ts in (rise, fall)), sep=",", file=f)

    paths = [t for ps in cells.values() for ts in ps.values() for t in ts if t is not None]
    print(f"DELAYS {'early' if args.early else 'late'}, {len(there)} gates, {len(cells)} with {len(paths)} delays of {min(paths):.3f} to {max(paths):.3f} ns, "
          f"{len(wires)} wires of up to {max(t for ts in wires.values() for t in ts if t is not None):.3f} ns of which {len(slow)} have a delay, "
          f"memories answer after {pick(memory, default=0):.3f} ns, {below} delays below 0 set to 0, {len(lost)} wires at gates which are not there")


if __name__ == "__main__":
    main()
