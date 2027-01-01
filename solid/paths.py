"""groups slow paths by register banks where they start and end, and says where their time goes

usage paths.py PATHS.json NETLIST.v [MOST]
"""

import collections
import json
import re
import sys

PLAIN = re.compile(r"_\d+_|net\d+|\w*(fanout|max_cap|max_slew|load_slew|load_cap|wire|rebuffer|place|hold|clone|split)\d+\w*|clk\w*")
ONE_IN = re.compile(r"sg13cmos5l_(buf|inv|dlygate\w*|delay\w*|sighold)_?\d*")
SLOW = re.compile(r"sg13cmos5l_(dlygate|delay)\w*")     # only there for hold
NS = 1e9
# what a slot hands to our pipeline in one bundle, lowest first
CTX = [(n, i) for n, size in (("x", 16), ("rc", 3), ("cd", 1), ("dd", 1), ("coe", 1), ("cv", 1), ("doe", 1), ("dv", 1), ("lb", 1), ("ls", 1),
                              ("hs", 2), ("wv", 1), ("ago", 17), ("guard", 7), ("mode", 14), ("pins", 15), ("h", 9), ("hr", 16), ("q", 16),
                              ("p", 16), ("z", 16), ("y", 16)) for i in range(size)]


def clean(name):
    return name.replace("\\", "").strip()


def netlist(path):
    """cell kind and pins of each instance"""
    cells = {}
    for kind, name, body in re.findall(r"^\s*((?:sg13|RM_)\w+)\s+(\\\S+ |\w+)\s*\((.*?)\);", open(path).read(), re.M | re.S):
        cells[clean(name)] = kind, {p: clean(n) for p, n in re.findall(r"\.(\w+)\s*\(\s*(.*?)\s*\)(?=\s*[,)]|\s*$)", body, re.S)}
    return cells


def namer(cells):
    """finds a name for each flop, on its own net or behind buffers"""
    loads = collections.defaultdict(list)
    for name, (kind, pins) in cells.items():
        if ONE_IN.fullmatch(kind):
            loads[pins.get("A", "")].append(pins.get("X") or pins.get("Y") or "")
    names = {}
    for name, (kind, pins) in cells.items():
        if "Q" in pins or "Q_N" in pins:
            nets, seen = [n for n in (pins.get("Q"), pins.get("Q_N")) if n], set()
            for net in nets:    # grows as it goes
                if net in seen:
                    continue
                seen.add(net)
                if not PLAIN.fullmatch(net):
                    names[name] = plain(net)
                    break
                nets += loads[net]
    return names


def plain(name):
    """name of a register where a net only has a name from a bundle of all slots"""
    if at := re.fullmatch(r"u_core\.(ctxs|pcs|roots|hs)\[(\d+)\]", name):
        size = {"ctxs": len(CTX), "pcs": 9, "roots": 4, "hs": 2}[at[1]]
        slot, bit = divmod(int(at[2]), size)
        what, bit = CTX[bit] if at[1] == "ctxs" else ({"pcs": "pc", "roots": "root", "hs": "hs"}[at[1]], bit)
        return f"u_core.slot[{slot}].t.{what}[{bit}]"
    return name


def bank(name):
    name = re.sub(r"slot\[\d+\]", "slot", name)
    return re.sub(r"\[\d+\]", "", name).replace("u_core.", "")


def main(path, net, most=3.0):
    cells = netlist(net)
    names = namer(cells)
    checks = json.load(open(path))["checks"]
    rows = []
    for c in checks:
        points = [p for p in c["source_path"]]
        pins = [(p["pin"], p.get("cell", ""), clean(p.get("instance", "")), float(p["arrival"]) * NS, p) for p in points]
        # data starts where a flop or memory puts a level out
        first = next((i for i in range(len(pins) - 1, -1, -1)
                      if re.search(r"dfrb|RM_IHP|lgcp", pins[i][1]) and re.search(r"/(Q|Q_N|A_DOUT.*|GCLK)$", pins[i][0])
                      and "GCLK" not in pins[i][0]), 0)
        launch = pins[first - 1][3] if first else 0.0
        took = collections.Counter()
        depth = count = 0
        through = []
        for (_, _, was_at, t0, _), (pin, kind, at, t1, p) in zip(pins[max(first - 1, 0):], pins[max(first, 1):]):
            if at == was_at:
                if kind.startswith("RM_"):
                    took["memory"] += t1 - t0
                elif "dfrb" in kind:
                    took["flop"] += t1 - t0
                elif SLOW.fullmatch(kind):
                    took["hold"] += t1 - t0
                elif ONE_IN.fullmatch(kind):
                    took["buffers"] += t1 - t0
                    count += 1
                else:
                    took["logic"] += t1 - t0
                    depth += 1
            else:
                took["wires"] += t1 - t0
            n = clean(p.get("net", ""))
            if n and not PLAIN.fullmatch(n) and bank(plain(n)) not in through:
                through.append(bank(plain(n)))
        start, end = pins[first][2], clean(c["endpoint"]).rsplit("/", 1)
        end_pin = bank(end[1]) if len(end) > 1 else ""
        a, b = names.get(start, start), names.get(end[0], clean(c["endpoint"]))
        target = c.get("target_clock_path") or [{"arrival": 0}]
        late = float(target[-1]["arrival"]) * NS
        rows.append({"slack": float(c["slack"]) * NS, "from": bank(a), "to": bank(b) + (f"/{end_pin}" if end_pin not in ("D", "") else ""),
                     "a": a, "b": b, "depth": depth, "count": count, "skew": late - launch,
                     "setup": -float(c.get("margin") or 0) * NS, "through": through, "points": pins[first:], **took})
    rows.sort(key=lambda r: r["slack"])
    part = "flop", "memory", "logic", "buffers", "hold", "wires", "setup", "skew"
    print(f"{len(rows)} endpoints under {most} ns, worst {rows[0]['slack']:.3f}" if rows else "no endpoint")
    edges = [x / 4 for x in range(-20, int(float(most) * 4) + 1)]
    print("endpoints below", ", ".join(f"{e}: {n}" for e in edges if (n := sum(r["slack"] < e for r in rows))))

    def show(title, key, count=45):
        groups = collections.defaultdict(list)
        for r in rows:
            groups[key(r)].append(r)
        print(f"\n{title}\n  worst  ends gates  bufs | " + " ".join(f"{p:>7}" for p in part))
        for name, g in sorted(groups.items(), key=lambda x: x[1][0]["slack"])[:count]:
            worst = g[0]
            print(f"{worst['slack']:7.3f} {len(g):5} {worst['depth']:5} {worst['count']:5} | " +
                  " ".join(f"{worst.get(p, 0):7.2f}" for p in part) + f"  {name}")

    show("by start and end, times of its worst path", lambda r: f"{r['from']} -> {r['to']}")
    show("by end", lambda r: r["to"])
    show("by start", lambda r: r["from"])
    mean = {p: sum(r.get(p, 0) for r in rows[:500]) / max(len(rows[:500]), 1) for p in part}
    print("\nmean of 500 worst", ", ".join(f"{p} {v:.2f}" for p, v in mean.items()))
    seen = set()
    for r in rows:
        if (r["from"], r["to"]) in seen or len(seen) >= 8:
            continue
        seen.add((r["from"], r["to"]))
        print(f"\n{r['slack']:.3f} {r['a']} -> {r['b']}, through {' '.join(r['through'])}")
        was = None
        for pin, kind, at, t, p in r["points"]:
            if re.search(r"/(X|Y|Q|Q_N|COUT|SUM|CO|S|A_DOUT.*)$", pin):
                print(f"  {t:7.3f} {0 if was is None else t - was:6.3f} {kind.replace('sg13cmos5l_', ''):12} "
                      f"load {float(p.get('capacitance', 0)) * 1e15:6.1f} fF edge {float(p.get('slew', 0)) * NS:.2f} {clean(p.get('net', ''))}")
                was = t


if __name__ == "__main__":
    main(*sys.argv[1:])
