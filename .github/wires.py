# prints which parts of the chip use the most wire, run inside openroad
import os
import re
from collections import defaultdict

from openroad import Design, Tech

tech = Tech()
design = Design(tech)
design.readDb(os.environ["ODB"])
block = design.getBlock()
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

# which slots feed a net and which slots it feeds, through gates but not past registers
SLOTS = (1 << 16) - 1
insts = list(block.getInsts())
is_reg = [bool(re.search(r"_dfr|_dl[hl]|_lgcp|RM_", i.getMaster().getName())) for i in insts]
home, drives, loads = {}, defaultdict(list), defaultdict(list)
for inst, reg in zip(insts, is_reg):
    for pin in inst.getITerms():
        net = pin.getNet()
        if net is None or net.getSigType() in ("POWER", "GROUND", "CLOCK"):
            continue
        (drives if pin.isOutputSignal() else loads)[inst.getId()].append(net.getId())
        if reg and pin.isOutputSignal():
            home[inst.getId()] = part(net.getName())
bit = lambda p: 1 << int(p[4:]) if p and p.startswith("slot") else 0
before, after = defaultdict(int), defaultdict(int)
for inst, reg in zip(insts, is_reg):
    if reg:
        for n in drives[inst.getId()]:
            before[n] |= bit(home.get(inst.getId()))
        for n in loads[inst.getId()]:
            after[n] |= bit(home.get(inst.getId()))
gates = [i.getId() for i, reg in zip(insts, is_reg) if not reg]
moved = True
while moved:
    moved = False
    for g in gates:
        come = go = 0
        for n in loads[g]:
            come |= before[n]
        for n in drives[g]:
            go |= after[n]
        for n in drives[g]:
            if come & ~before[n]:
                before[n] |= come
                moved = True
        for n in loads[g]:
            if go & ~after[n]:
                after[n] |= go
                moved = True

flow = defaultdict(lambda: [0, 0.0, 0.0])
size = defaultdict(lambda: [0, 0.0, 0.0])
word = lambda n: "none" if n == 0 else "one" if n == 1 else "many"
for net in block.getNets():
    if net.getSigType() in ("POWER", "GROUND"):
        continue
    box = net.getTermBBox()
    w, h = box.dx() / um, box.dy() / um
    a, b = bin(before[net.getId()] & SLOTS).count("1"), bin(after[net.getId()] & SLOTS).count("1")
    reach = next((k for k in (30, 100, 300, 600, 1200) if w + h < k), 9999)
    for table, key in ((flow, f"from {word(a)} to {word(b)}"), (size, f"under {reach} um")):
        table[key][0] += 1
        table[key][1] += w
        table[key][2] += h
for title, table in (("slots feeding a net and fed by it", flow), ("length", size)):
    print(title)
    for key, v in sorted(table.items(), key=lambda i: -i[1][1]):
        print(f"{v[0]:7} {v[1]:9.0f} {v[2]:9.0f}  {key}")
