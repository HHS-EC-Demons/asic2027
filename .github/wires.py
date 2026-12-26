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


def length(net):
    """um across and up of a shortest tree over all pins of a net, some 10 percent more than a router needs"""
    left = []
    for t in net.getITerms():
        b = t.getInst().getBBox()
        left.append(((b.xMin() + b.xMax()) / 2, (b.yMin() + b.yMax()) / 2))
    for t in net.getBTerms():
        b = t.getBBox()
        left.append(((b.xMin() + b.xMax()) / 2, (b.yMin() + b.yMax()) / 2))
    across = up = 0.0
    if not left:
        return across, up
    x, y = left.pop()
    near = [(abs(a - x) + abs(b - y), x, y) for a, b in left]
    while left:
        i = min(range(len(left)), key=lambda k: near[k][0])
        (x, y), (_, fx, fy) = left[i], near[i]
        across += abs(x - fx)
        up += abs(y - fy)
        left[i], near[i] = left[-1], near[-1]
        left.pop()
        near.pop()
        for k, (a, b) in enumerate(left):
            d = abs(a - x) + abs(b - y)
            if d < near[k][0]:
                near[k] = (d, x, y)
    return across / um, up / um


size_of = {}
kinds = defaultdict(lambda: [0, 0.0, 0.0])
names = defaultdict(lambda: [0, 0.0, 0.0])
for net in block.getNets():
    if net.getSigType() in ("POWER", "GROUND"):
        continue
    parts = {part(t.getInst().getName()) for t in net.getITerms()}
    w, h = size_of[net.getId()] = length(net)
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
gates = [i.getId() for i, reg in zip(insts, is_reg) if not reg]


def spread(marks):
    """marks of registers in front of and behind each net, all marks as bits of one number"""
    before, after = defaultdict(int), defaultdict(int)
    for inst, reg in zip(insts, is_reg):
        if reg:
            for n in drives[inst.getId()]:
                before[n] |= marks(inst)
            for n in loads[inst.getId()]:
                after[n] |= marks(inst)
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
    return before, after


def slot_of(inst):
    p = home.get(inst.getId()) or ""
    return 1 << int(p[4:]) if p.startswith("slot") else 0


before, after = spread(slot_of)

flow = defaultdict(lambda: [0, 0.0, 0.0])
size = defaultdict(lambda: [0, 0.0, 0.0])
pins = defaultdict(lambda: [0, 0.0, 0.0])
word = lambda n: "none" if n == 0 else "one" if n == 1 else "many"
for net in block.getNets():
    if net.getSigType() in ("POWER", "GROUND"):
        continue
    w, h = size_of[net.getId()]
    a, b = bin(before[net.getId()] & SLOTS).count("1"), bin(after[net.getId()] & SLOTS).count("1")
    reach = next((k for k in (30, 100, 300, 600, 1200) if w + h < k), 9999)
    n = net.getITermCount()
    many = next((k for k in (2, 4, 8, 16, 32, 64, 128) if n <= k), 9999)
    for table, key in ((flow, f"from {word(a)} to {word(b)}"), (size, f"under {reach} um"), (pins, f"to {many} pins")):
        table[key][0] += 1
        table[key][1] += w
        table[key][2] += h
for title, table in (("slots feeding a net and fed by it", flow), ("length", size), ("pins", pins)):
    print(title)
    for key, v in sorted(table.items(), key=lambda i: -i[1][1]):
        print(f"{v[0]:7} {v[1]:9.0f} {v[2]:9.0f}  {key}")

# which registers long wires come from and go to
numbers, titles = {}, []


def title_of(inst):
    if inst.getMaster().isBlock():
        name = part(inst.getName())
    else:
        nets = [pin.getNet() for pin in inst.getITerms() if pin.isOutputSignal() and pin.getNet()]
        name = re.sub(r"\d+", "#", nets[0].getName().replace("\\", "")) if nets else "none"
        name = re.sub(r"^u_core\.|\bt\.|\[#\]", "", name)
    if name not in numbers:
        numbers[name] = len(titles)
        titles.append(name)
    return 1 << numbers[name]


def short(marks):
    names = [t for i, t in enumerate(titles) if marks >> i & 1]
    return " ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "") or "pads"


before, after = spread(title_of)
pairs = defaultdict(lambda: [0, 0.0, 0.0])
for net in block.getNets():
    if net.getSigType() in ("POWER", "GROUND"):
        continue
    w, h = size_of[net.getId()]
    if w > 150:
        row = pairs[f"{short(before[net.getId()])}  TO  {short(after[net.getId()])}"]
        row[0] += 1
        row[1] += w
        row[2] += h
print("registers at both ends of wires over 150 um across")
for key, v in sorted(pairs.items(), key=lambda i: -i[1][1])[:120]:
    print(f"{v[0]:7} {v[1]:9.0f} {v[2]:9.0f}  {key}")
