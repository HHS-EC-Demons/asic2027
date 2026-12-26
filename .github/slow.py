"""lists slowest paths of a timing report, grouped by where they start and end"""

import collections
import re
import sys


def part(name):
    """one name for all bits of a register in all slots"""
    return re.sub(r"\\|_reg|\$_\w+|_\d+_$", "", re.sub(r"\[\d+\]", "[]", name))


for path in sys.argv[1:]:
    paths = open(path).read().split("Startpoint: ")[1:]
    groups = collections.defaultdict(list)
    for p in paths:
        end = re.search(r"Endpoint: (\S+)", p)
        slack = re.findall(r"^\s*(-?[\d.]+)\s+slack", p, re.M)
        if end and slack:
            groups[part(p.split()[0]), part(end[1])].append((float(slack[-1]), p))
    print(f"{path}, {len(paths)} paths")
    order = sorted(groups.items(), key=lambda g: min(g[1])[0])
    for (start, end), rows in order[:25]:
        print(f"{min(rows)[0]:8.2f} ns {len(rows):5} paths  {start}  to  {end}")
    if order:
        for line in min(order[0][1])[1].splitlines():
            if re.search(r"[v^] ", line):
                print("   ", " ".join(line.split()))
