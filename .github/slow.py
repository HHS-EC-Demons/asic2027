"""lists slowest paths of a timing report, grouped by nets where they start and end"""

import collections
import re
import sys


def kind(net):
    """one name for all bits of a register in all slots"""
    return re.sub(r"\d+", "#", net.replace("\\", ""))


def nets(path, start, end):
    """names of nets a path takes after its first register"""
    after = path.split(start + "/Q", 1)[-1]
    before = re.split(re.escape(end) + r"/\w+ ", after, maxsplit=1)[0]
    return re.findall(r"(\S+) \(net", before)


for name in sys.argv[1:]:
    paths = open(name).read().split("Startpoint: ")[1:]
    groups = collections.defaultdict(list)
    for p in paths:
        start, end = p.split()[0], re.search(r"Endpoint: (\S+)", p)
        slack = re.findall(r"^\s*(-?[\d.]+)\s+slack", p, re.M)
        if end and slack:
            took = nets(p, start, end[1]) or [start]
            named = [kind(n) for n in took if not re.fullmatch(r"_\d+_|net\d+", n)]
            groups[" ".join(dict.fromkeys(named)) or kind(took[0])].append((float(slack[-1]), len(took), p))
    print(f"{name}, {len(paths)} paths")
    order = sorted(groups.items(), key=lambda g: min(g[1])[0])
    for through, rows in order[:30]:
        print(f"{min(rows)[0]:8.2f} ns {len(rows):5} paths {min(rows)[1]:3} nets  {through[:150]}")
    if order:
        for line in min(order[0][1])[2].splitlines():
            if re.search(r"[v^] ", line):
                print("   ", " ".join(line.split()))
