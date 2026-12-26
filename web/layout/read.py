"""reads what a finished layout is made of, sizes from lef, logic from liberty, places and wires from def"""

import re


def lef(path):
    """size, pins and metal of every cell, in micrometres"""
    cells, cell, pin, layer = {}, None, None, None
    for line in open(path):
        w = line.split()
        if not w:
            continue
        if w[0] == "MACRO":
            cell = cells[w[1]] = {"name": w[1], "size": None, "pins": {}, "metal": []}
            pin = None
        elif cell is None:
            continue
        elif w[0] == "SIZE":
            cell["size"] = float(w[1]), float(w[3])
        elif w[0] == "PIN":
            pin = cell["pins"][w[1]] = {"way": None, "use": None, "metal": []}
        elif w[0] == "OBS":
            pin = None
        elif w[0] == "DIRECTION" and pin:
            pin["way"] = w[1]
        elif w[0] == "USE" and pin:
            pin["use"] = w[1]
        elif w[0] == "LAYER":
            layer = w[1]
        elif w[0] == "RECT":
            (pin or cell)["metal"].append((layer, *map(float, w[1:5])))
        elif w[0] == "END" and w[1:] == [cell["name"]]:
            cell = None
    return cells


def groups(text):
    """liberty text as nested lists, (kind, name, attributes, parts)"""
    top = ("", "", {}, [])
    open_ones = [top]
    line = re.compile(r'\s*(?:(\w+)\s*\(([^)]*)\)\s*\{|(\w+)\s*:\s*("[^"]*"|[^;"]*?)\s*;|(\}))')
    for part in text.replace("\\\n", " ").split("\n"):
        got = line.match(part)
        if not got:
            continue
        kind, name, key, value, close = got.groups()
        if close:
            open_ones.pop()
        elif kind:
            new = (kind, name.strip(' "'), {}, [])
            open_ones[-1][3].append(new)
            open_ones.append(new)
        else:
            open_ones[-1][2][key] = value.strip('"')
    return top


def table(text, pins):
    """output for every mix of inputs, first pin is lowest bit"""
    if not re.fullmatch(r"[\w\s()!*+^]*", text):
        raise ValueError(f"unknown function {text}")
    text = text.replace("!", "~").replace("*", "&").replace("+", "|")
    out = 0
    for mix in range(1 << len(pins)):
        bits = {p: str(mix >> i & 1) for i, p in enumerate(pins)}
        out |= (eval(re.sub(r"[A-Za-z]\w*", lambda m: bits[m[0]], text)) & 1) << mix
    return out


def liberty(path):
    """logic of every cell, truth tables for gates and pin names for flip-flops and clock gates"""
    cells = {}
    library = groups(open(path).read())[3][0]
    for kind, name, attributes, parts in library[3]:
        if kind != "cell":
            continue
        cell = cells[name] = {"in": [], "out": {}, "keep": None}
        pins = [p for p in parts if p[0] == "pin"]
        cell["in"] = [p[1] for p in pins if p[2].get("direction") == "input"]
        keep = [p for p in parts if p[0] in ("ff", "latch", "statetable")]
        if keep:
            cell["keep"] = keep[0][0], keep[0][1], keep[0][2]
        for _, pin, at, _ in pins:
            if at.get("direction") == "output":
                cell["out"][pin] = at.get("function") or at.get("state_function")
        if not keep:
            cell["out"] = {p: table(f, cell["in"]) for p, f in cell["out"].items() if f}
    return cells


def layout(path):
    """places of cells, wires of nets and pins of a chip, in nanometres"""
    text = open(path).read()
    die = [int(v) for v in re.search(r"DIEAREA \( (\d+) (\d+) \) \( (\d+) (\d+) \)", text).groups()]
    cells = {}
    part = text[text.index("\nCOMPONENTS") : text.index("\nEND COMPONENTS")]
    for name, kind, x, y, turn in re.findall(
        r"- (\S+) (\S+)[^;]*?\+ (?:PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\w+)", part
    ):
        cells[name.replace("\\", "")] = kind, int(x), int(y), turn
    nets = {}
    part = text[text.index("\nNETS") : text.index("\nEND NETS")]
    for net in part.split("\n    - ")[1:]:
        head, *routes = re.split(r"\+ ROUTED |\n\s*NEW ", net)
        name, *rest = head.split()
        ends = [(a.replace("\\", ""), b) for a, b in re.findall(r"\( (\S+) (\S+) \)", head)]
        lines, vias = [], []
        for route in routes:
            w = route.split()
            layer, points, via, i = w[0], [], None, 1
            while i < len(w):
                if w[i] == "(":
                    x, y = w[i + 1], w[i + 2]
                    points.append((points[-1][0] if x == "*" else int(x), points[-1][1] if y == "*" else int(y)))
                    i = w.index(")", i) + 1
                elif w[i] == "RECT":
                    break
                elif w[i] in (";", "+"):
                    break
                else:
                    via = w[i] if w[i].startswith("Via") else via
                    i += 1
            for a, b in zip(points, points[1:]):
                lines.append((layer, *a, *b))
            if via:
                vias.append((via, *points[-1]))
        nets[name.replace("\\", "")] = ends, lines, vias
    pins = {}
    part = text[text.index("\nPINS") : text.index("\nEND PINS")]
    for pin in part.split("\n    - ")[1:]:
        way = re.search(r"\+ DIRECTION (\w+)", pin)[1]
        at = re.search(r"\+ (?:PLACED|FIXED) \( (-?\d+) (-?\d+) \)", pin)
        pins[pin.split()[0].replace("\\", "")] = way, *map(int, at.groups())
    return die, cells, nets, pins


def stripes(path):
    """power lines on top metal, (net, width, x, low end, high end) in nanometres"""
    text = open(path).read()
    part = text[text.index("\nSPECIALNETS") : text.index("\nEND SPECIALNETS")]
    out = []
    for net in part.split("\n    - ")[1:]:
        for width, x0, y0, x1, y1 in re.findall(
            r"(?:ROUTED|NEW) Metal4 (\d+) \+ SHAPE STRIPE \( (\d+) (\d+) \) \( (\S+) (\S+) \)", net
        ):
            if x1 in ("*", x0) and y1 != "*":
                out.append((net.split()[0], int(width), int(x0), *sorted((int(y0), int(y1)))))
    return out


def delays(path):
    """how long each cell takes to answer, in picoseconds, from an sdf file"""
    out = {}
    for cell in open(path).read().split("(CELL\n")[1:]:
        name = re.search(r"\(INSTANCE ([^\s)]+)\)", cell)
        times = [float(t) for path in re.findall(r"\(IOPATH (.*)", cell) for t in re.findall(r"\(([\d.]+):", path)]
        if name and times:
            out[name[1].replace("\\", "")] = 1000 * sum(times) / len(times)
    return out
