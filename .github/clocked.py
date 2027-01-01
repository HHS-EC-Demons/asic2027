"""lists registers whose clock never stops, from a netlist right after synthesis"""

import collections
import re
import sys

gates, always = collections.Counter(), collections.defaultdict(collections.Counter)
for name, body in re.findall(r"^module \\?(\S+?)\s*\(.*?;\n(.*?)^endmodule", open(sys.argv[1]).read(), re.M | re.S):
    for kind, pins in re.findall(r"^\s*(sg13cmos5l_\w+)\s+\S+\s*\((.*?)\);", body, re.M | re.S):
        at = dict(re.findall(r"\.(\w+)\(\s*(.*?)\s*\)", pins))
        if "dfrbp" in kind:
            clock = at["CLK"].strip("\\ ")
            if clock == "clk":
                always[name][re.sub(r"\[?\d+\]?", "#", re.sub(r"slot\[\d+\]", "slot", at.get("Q", at.get("Q_N", "")).strip("\\ ")))] += 1
        elif "lgcp" in kind:
            gates[name] += 1
for name, count in gates.items():
    print(count, "clock gates in", name)
for name, count in always.items():
    print(sum(count.values()), "registers without a clock gate in", name)
    print("  ", ", ".join(f"{n} {q}" for q, n in count.most_common(70)))
