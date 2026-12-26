"""prints what a layout holds, before packing"""

import collections
import re
import sys

import read

made, lef, lib = sys.argv[1:4]
name = "tt_um_hhs_asic2027"
sizes = read.lef(lef)
logic = read.liberty(lib)
die, cells, nets = read.layout(f"{made}/runs/wokwi/final/def/{name}.def")
print("die", die, "cells", len(cells), "nets", len(nets))
kinds = collections.Counter(k.replace("sg13cmos5l_", "") for k, *_ in cells.values())
print("kinds", dict(kinds.most_common()))
print("turns", collections.Counter(c[3] for c in cells.values()))
for k in ("sg13cmos5l_lgcp_1", "sg13cmos5l_slgcp_1", "sg13cmos5l_dfrbpq_1", "sg13cmos5l_mux4_1", "sg13cmos5l_a21o_1"):
    print(k, logic[k])

lines = collections.Counter()
off = collections.Counter()
for _, l, v in nets.values():
    for layer, x0, y0, x1, y1 in l:
        lines[layer, "x" if y0 == y1 else "y" if x0 == x1 else "?"] += 1
        off[x0 % 480 == 0 and x1 % 480 == 0, y0 % 420 == 0 and y1 % 420 == 0] += 1
    for via, x, y in v:
        lines[via] += 1
        off["via", x % 480 == 0, y % 420 == 0] += 1
print("lines", lines)
print("grid", off)

flops, gates = collections.Counter(), collections.Counter()
of = {}
for net, (ends, _, _) in nets.items():
    for inst, pin in ends:
        of[inst, pin] = net
for inst, (kind, *_) in cells.items():
    if "_dfrb" in kind:
        q = of.get((inst, "Q")) or of.get((inst, "Q_N"))
        flops[re.sub(r"\d+", "#", q or "none")] += 1
    if "lgcp" in kind:
        gates[re.sub(r"\d+", "#", of.get((inst, "GATE"), "none"))] += 1
print("flops", sum(flops.values()))
for k, n in flops.most_common():
    print(n, k)
print("clock gates", sum(gates.values()), gates.most_common(20))
print([(n, e) for n, (e, _, _) in nets.items() if ("PIN", "clk") in e or ("PIN", "rst_n") in e])
