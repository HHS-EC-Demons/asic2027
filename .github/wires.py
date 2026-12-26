# prints which parts of the chip use the most wire, run inside openroad
import os
import re
from collections import defaultdict

import odb
from openroad import Tech

db = Tech().getDB()
db = odb.read_db(db, os.environ["ODB"]) or db
block = db.getChip().getBlock()
um = block.getDbUnitsPerMicron()


def part(name):
    name = name.replace("\\", "")
    m = re.search(r"slot\[(\d+)\]", name)
    if m:
        return "slot" + m[1]
    m = re.search(r"\b(u_family|u_wires|u_alu|u_tape|u_imem|u_dmem|u_host)\b", name)
    if m:
        return m[1]
    return "core" if "u_core" in name else "top"


kinds = defaultdict(lambda: [0, 0.0, 0.0])
names = defaultdict(lambda: [0, 0.0, 0.0])
for net in block.getNets():
    if net.getSigType() in ("POWER", "GROUND"):
        continue
    parts = {part(t.getInst().getName()) for t in net.getITerms()}
    box = net.getTermBBox()
    w, h = box.dx() / um, box.dy() / um
    slots = {p for p in parts if p.startswith("slot")}
    rest = sorted(parts - slots)
    kind = {0: "", 1: "one slot"}.get(len(slots), "many slots")
    kind = " + ".join([k for k in [kind] + rest if k])
    name = re.sub(r"\d+", "#", net.getName().replace("\\", ""))
    for table, key in ((kinds, kind), (names, name)):
        table[key][0] += 1
        table[key][1] += w
        table[key][2] += h

for title, table, rows in (("parts", kinds, 30), ("names", names, 60)):
    total = [sum(v[i] for v in table.values()) for i in range(3)]
    print(f"{title}: {total[0]} nets, {total[1]:.0f} um across, {total[2]:.0f} um up")
    for key, v in sorted(table.items(), key=lambda i: -i[1][1])[:rows]:
        print(f"{v[0]:7} {v[1]:9.0f} {v[2]:9.0f}  {key}")
