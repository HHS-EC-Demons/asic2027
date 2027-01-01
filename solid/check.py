"""physical checks of a finished layout in made/ which its own flow leaves out

usage check.py supply | timing | limits | enable | inputs | maximal | antenna | density
"""

import collections
import concurrent.futures
import glob
import json
import os
import pathlib
import re
import subprocess
import sys

TOOLS = "ghcr.io/librelane/librelane:3.1.0"
PDK = "/home/runner/pdk/ihp-sg13cmos5l"
TOP = "tt_um_hhs_asic2027"
OUT = pathlib.Path("solid/out")
CORNERS = {"slow": ("slow_1p08V_125C",) * 2, "typ": ("typ_1p20V_25C",) * 2, "fast": ("fast_1p32V_m40C", "fast_1p32V_m55C")}
FULL = {"slow": "nom_slow_1p08V_125C", "typ": "nom_typ_1p20V_25C", "fast": "nom_fast_1p32V_m40C"}
VOLTS = {"slow": 1.08, "typ": 1.2, "fast": 1.32}
KINDS = "RM_IHPSG13_1P_512x32_c2_bm_bist", "RM_IHPSG13_1P_512x16_c2_bm_bist"
# our host port and our programs each have flops of their own for sck and mosi, and rst_n clears two flops
FIRSTS = {"ui_in[6]": 2, "ui_in[7]": 2, "rst_n": 2}
# wire capacitance and resistance as a part of what was extracted, and 3 times as a fault on purpose
WIRES = {"as_is": (1, 1), "c80": (.8, 1), "c90": (.9, 1), "c110": (1.1, 1), "c120": (1.2, 1), "c130": (1.3, 1),
         "r110": (1, 1.1), "r120": (1, 1.2), "r130": (1, 1.3), "both130": (1.3, 1.3), "c300": (3, 1)}


def layout():
    return str(pathlib.Path(glob.glob(f"made/**/final/nl/{TOP}.nl.v", recursive=True)[0]).parent.parent)


def tool(env, *command):
    here = os.getcwd()
    opts = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{here}:{here}", "-w", here, "-v", "/home/runner/pdk:/home/runner/pdk",
                          *opts, TOOLS, *command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return run.returncode, run.stdout


def libs(corner):
    cells, memories = CORNERS[corner]
    return " ".join([f"{PDK}/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{cells}.lib",
                     *(f"{PDK}/libs.ref/sg13cmos5l_sram/lib/{k}_{memories}.lib" for k in KINDS)])


def past_limits():
    """pins of our memories past a limit, from reports of each corner"""
    out = {}
    for corner, full in FULL.items():
        report = next(f for f in sorted(glob.glob(f"made/**/*stapostpnr*/{full}/checks.rpt", recursive=True)))
        limits = open(report).read().split("-violators", 1)[-1].split("report_parasitic_annotation", 1)[0]
        for limit, rows in re.findall(r"^(max \w+)\n(.*?)(?=^max |\Z)", limits, re.M | re.S):
            lines = [x.split() for x in rows.splitlines() if "VIOLATED" in x]
            out[corner, limit] = len(lines), [(x[0].replace("\\", ""), *map(float, x[1:4])) for x in lines if ".ram/" in x[0]]
    return out


def sta():
    """slack with each wire model, slack at memory pins past a limit and delay at each pin of our chip, at three corners"""
    spef = open(f"{layout()}/spef/nom/{TOP}.nom.spef").read()
    for tag, (c, r) in WIRES.items():
        text = spef
        for unit, times in ("C", c), ("R", r):
            text, n = re.subn(rf"^(\*{unit}_UNIT\s+)([\d.]+)", lambda m: f"{m[1]}{float(m[2]) * times:.6g}", text, count=1, flags=re.M)
            assert n == 1, f"no {unit}_UNIT"
        (OUT / f"{tag}.spef").write_text(text)
    pins = sorted({row[0] for _, rows in past_limits().values() for row in rows})

    def one(corner):
        return tool({"LIBS": libs(corner), "LAYOUT": layout(), "CORNER": corner, "TAGS": " ".join(WIRES), "PINS": " ".join(pins)},
                    "sta", "-no_splash", "-exit", "solid/timing.tcl")

    text = ""
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for corner, (code, log) in zip(CORNERS, pool.map(one, CORNERS)):
            (OUT / f"sta_{corner}.log").write_text(log)
            if code or "AT " + corner + " end" not in log:
                print(log[-4000:])
                raise SystemExit(f"timing at {corner} ended early")
            text += log
    return text


def timing():
    text, bad = sta(), 0
    metrics = json.load(open(f"{layout()}/metrics.json"))
    rows = {(c, t): (float(a), float(b)) for c, t, a, b in re.findall(r"^SLACK (\w+) (\w+) (\S+) (\S+)$", text, re.M)}
    print("| corner | wires | setup ns | hold ns | highest clock MHz |\n|---|---|---|---|---|")
    for (corner, tag), (setup, hold) in rows.items():
        print(f"| {corner} | {tag} | {setup:.3f} | {hold:.3f} | {1000 / (16.666 - setup):.1f} |")
    for corner, full in FULL.items():
        for i, kind in enumerate(("setup", "hold")):
            was = metrics[f"timing__{kind}__ws__corner:{full}"]
            if abs(rows[corner, "as_is"][i] - was) > .002:
                print(f"{corner} {kind} is {rows[corner, 'as_is'][i]} here and {was} in its own flow")
                bad += 1
    fault = rows["slow", "c300"][0] < 0
    print("3 times as much capacitance", "fails, as it must" if fault else "passes, so this check proves nothing")
    return bad + (not fault)


def limits():
    found, slack = past_limits(), {}
    for corner, name, setup, hold in re.findall(r"^PIN (\w+) (\S+) (\S+) (\S+)$", sta(), re.M):
        slack[corner, name] = setup, hold
    metrics = json.load(open(f"{layout()}/metrics.json"))
    for (corner, limit), (count, rows) in found.items():
        name = {"max slew": "slew", "max capacitance": "cap", "max fanout": "fanout"}[limit]
        official = metrics.get(f"design__max_{name}_violation__count__corner:{FULL[corner]}")
        print(f"{corner}, {limit}, {count} pins past it, {official} in its own flow, {len(rows)} at memories")
    print("| corner | limit | pin | limit | value | setup ns | hold ns |\n|---|---|---|---|---|---|---|")
    for (corner, limit), (_, rows) in found.items():
        for pin, most, value, _ in rows:
            print(f"| {corner} | {limit} | {pin} | {most:.3f} | {value:.3f} | {' | '.join(slack.get((corner, pin), ('none', 'none')))} |")
    return 0


def enable():
    text, at = sta(), {}
    for part in re.split(r"^(?=AT )", text, flags=re.M)[1:]:
        head, body = part.split("\n", 1)
        _, corner, bus, i, edge, mode = head.split()
        arrive = re.search(r"^\s*(-?[\d.]+)\s+data arrival time", body, re.M)
        ahead = re.search(r"^\s*(-?[\d.]+)\s+-?[\d.]+ [v^] input external delay", body, re.M)
        slack = re.search(r"^\s*(-?[\d.]+)\s+slack", body, re.M)
        if arrive:
            at[corner, bus, i, edge, mode] = float(arrive[1]) - (float(ahead[1]) if ahead else 0), float(slack[1]) if slack else None
    print("| corner | wire | enable on | value falls | driven high ns | enable off | value rises | driven high ns |\n" + "|---" * 8 + "|")
    worst = collections.defaultdict(float)
    for corner in CORNERS:
        for i in "01234567":
            get = lambda bus, edge: [at[corner, bus, i, edge, m][0] for m in ("min", "max")]
            on, falls, off, rises = get("uio_oe", "rise"), get("uio_out", "fall"), get("uio_oe", "fall"), get("uio_out", "rise")
            pull, free = falls[1] - on[0], off[1] - rises[0]
            worst[corner, "a pull"] = max(worst[corner, "a pull"], pull)
            worst[corner, "a release"] = max(worst[corner, "a release"], free)
            print(f"| {corner} | uio{i} | {on[0]:.3f} to {on[1]:.3f} | {falls[0]:.3f} to {falls[1]:.3f} | {max(pull, 0):.3f} "
                  f"| {off[0]:.3f} to {off[1]:.3f} | {rises[0]:.3f} to {rises[1]:.3f} | {max(free, 0):.3f} |")
    for (corner, when), ns in worst.items():
        print(f"{corner}, longest time driven high at {when} {ns:.3f} ns")
    print("| corner | pin | shortest ns | longest ns | slack ns |\n|---|---|---|---|---|")
    for corner in CORNERS:
        for bus, edges in ("uo_out", ("rise", "fall")), ("ui_in", ("any",)), ("uio_in", ("any",)):
            for i in "01234567":
                low = [at[corner, bus, i, e, "min"] for e in edges if (corner, bus, i, e, "min") in at]
                high = [at[corner, bus, i, e, "max"] for e in edges if (corner, bus, i, e, "max") in at]
                if low and high:
                    least = [s for _, s in low + high if s is not None]
                    print(f"| {corner} | {bus}{i} | {min(low)[0]:.3f} | {max(high)[0]:.3f} | {min(least) if least else 'none'} |")
    return 0


def inputs():
    """each input changes beside our clock, so one flop alone may read it, and one more alone may read this flop"""
    def one(corner):
        return tool({"LIBS": libs(corner), "LAYOUT": layout(), "CORNER": corner}, "sta", "-no_splash", "-exit", "solid/inputs.tcl")

    bad, most, rows = 0, 0, {}
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for corner, (code, log) in zip(CORNERS, pool.map(one, CORNERS)):
            (OUT / f"inputs_{corner}.log").write_text(log)
            if code or f"IN {corner} end" not in log:
                print(log[-4000:])
                raise SystemExit(f"inputs at {corner} ended early")
            for port, first, count, second, slack in re.findall(rf"^IN {corner} (\S+) (\S+) (\d+) (\S*) (\S+)$", log, re.M):
                if not first.startswith("ANTENNA"):     # a diode against charge while our chip is made
                    rows.setdefault(port, {}).setdefault(first, {})[corner] = int(count), second, slack
            most = max([most] + [int(n) for n in re.findall(rf"^FAR {corner} \S+ (\d+)$", log, re.M)])
    print("| input | first flop | flops behind it | time to settle ns slow | typical | fast |\n|---|---|---|---|---|---|")
    for port, firsts in sorted(rows.items()):
        for first, at in firsts.items():
            print(f"| {port} | {first} | {at['slow'][0]} | {' | '.join(at[c][2] for c in CORNERS)} |")
            bad += at["slow"][0] != 1 and port != "rst_n"
        bad += len(firsts) != FIRSTS.get(port, 1)
    print("most flops behind a second flop", most, "so this check can count" if most > 1 else "so this check proves nothing")
    return bad + (most < 2)


def open_memories():
    """copies of both memory abstracts with no Metal4 obstruction

    theirs covers a gap between two supply pins of each column, where a real memory has no metal at all, so a stripe across it
    counts as a short. nothing else changes and no layout sees these copies"""
    made = []
    for kind in KINDS:
        lines, out, inside, skip, gone = open(f"{PDK}/libs.ref/sg13cmos5l_sram/lef/{kind}.lef").read().splitlines(), [], False, False, 0
        for line in lines:
            word = line.split()
            if word[:1] == ["OBS"]:
                inside = True
            elif inside and word[:1] == ["LAYER"]:
                skip = word[1] == "Metal4"
            elif inside and word[:1] == ["END"]:
                inside = skip = False
            if skip:
                gone += 1
            else:
                out.append(line)
        assert gone > 1, f"{kind} has no Metal4 obstruction"
        (OUT / f"{kind}.lef").write_text("\n".join(out) + "\n")
        made.append(str(OUT / f"{kind}.lef"))
        print(f"{kind}, {gone - 1} Metal4 obstructions left out of a copy")
    return " ".join(made)


def supply():
    theirs = " ".join(f"{PDK}/libs.ref/sg13cmos5l_sram/lef/{k}.lef" for k in KINDS)
    ours = open_memories()
    lef = f"{PDK}/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_"
    tasks = {"slow": ("slow", ours, "", ""), "fast": ("fast", ours, "", ""), "abstract as it came": ("slow", theirs, "", "yes")}
    for memory in "u_core.u_imem.ram", "u_core.u_dmem.ram", "u_core.u_tape.u_mem.ram":
        for net in "VPWR", "VGND":
            tasks[f"no {net} over {memory}"] = "slow", ours, f"{memory} {net}", "yes"

    def one(task):
        corner, memories, cut, only = task
        return tool({"TECH": lef + "tech.lef", "CELLS": lef + "stdcell.lef", "MEMORIES": memories, "LIBS": libs(corner), "LAYOUT": layout(),
                     "VOLTS": VOLTS[corner], "CUT": cut, "ONLY_GRID": only}, "openroad", "-no_splash", "-exit", "solid/supply.tcl")

    logs, bad = {}, 0
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for name, (code, log) in zip(tasks, pool.map(one, tasks.values())):
            logs[name] = log
            (OUT / f"supply_{name.replace(' ', '_')}.log").write_text(log)
            grid = dict(re.findall(r"^GRID (\w+) (whole|broken)", log, re.M))
            count = collections.Counter(re.findall(r"PSM-\d+", log))
            print(f"{name}, {grid}, exit {code}, {dict(count)}")
            fault = name.startswith("no ")
            want = {"VPWR": "whole", "VGND": "whole"}
            if fault:
                want[name.split()[1]] = "broken"
                bad += "CUT 0 " in log or "CUT " not in log
            if grid != want and name != "abstract as it came":
                print("\n".join(x for x in log.splitlines() if "PSM" not in x)[-3000:])
                print("\n".join([x for x in log.splitlines() if "PSM" in x][:12]))
                bad += 1
    for name in "slow", "fast":
        print(f"== {name}")
        print("\n".join(x for x in logs[name].splitlines() if re.search(r"DROP|IR drop|voltage|Total|Macro|Error|ERROR", x)))
    return bad


def memory_places(chip, top):
    return [i.bbox().to_dtype(chip.dbu).enlarged(.5, .5) for i in top.each_inst() if i.cell.name in KINDS]


def errors(report, places):
    """errors of each rule, as all, over a memory and elsewhere with places of a few"""
    import klayout.rdb as rdb
    base = rdb.ReportDatabase("errors")
    base.load(str(report))
    out = {}
    for item in base.each_item():
        rule = base.category_by_id(item.category_id()).name()
        boxes = [v.box() if v.is_box() else (v.polygon() if v.is_polygon() else v.edge_pair() if v.is_edge_pair() else v.edge()).bbox()
                 for v in item.each_value() if v.is_polygon() or v.is_edge_pair() or v.is_edge() or v.is_box()]
        cell = base.cell_by_id(item.cell_id()).name()
        over = bool(boxes) and all(any(b.contains(x.p1) and b.contains(x.p2) for b in places) for x in boxes)
        one = out.setdefault(rule, [0, 0, []])
        one[0] += 1
        one[1] += over
        if not over and len(one[2]) < 3:
            one[2].append(f"{cell} " + " ".join(str(b) for b in boxes[:1]))
    return out


def planted():
    """a small memory with a far too small Metal2 square, and one inverter whose input holds a very large Metal2 plate"""
    import klayout.db as db
    chip = db.Layout()
    chip.read(f"{PDK}/libs.ref/sg13cmos5l_sram/gds/{KINDS[1]}.gds")
    top = chip.cell(KINDS[1])
    box = top.bbox()
    metal2 = chip.layer(10, 0)
    top.shapes(metal2).insert(db.Box(box.right + 20000, box.top, box.right + 20200, box.top + 200))
    cells = db.Layout()
    cells.read(f"{PDK}/libs.ref/sg13cmos5l_stdcell/gds/sg13cmos5l_stdcell.gds")
    gate = chip.create_cell("planted_gate")
    gate.copy_tree(cells.cell("sg13cmos5l_inv_1"))
    spot = next(s.text.trans.disp for kind in (25, 2) for s in gate.shapes(chip.layer(8, kind)).each() if s.is_text() and s.text.string == "A")
    gate.shapes(chip.layer(19, 0)).insert(db.Box(-95, -95, 95, 95).moved(spot.x, spot.y))
    gate.shapes(metal2).insert(db.Box(-300000, -300000, 300, 300).moved(spot.x, spot.y))
    top.insert(db.CellInstArray(gate.cell_index(), db.Trans(box.left, box.bottom - 50000)))
    for c in chip.top_cells():
        if c.cell_index() != top.cell_index():
            c.prune_cell()
    chip.write(str(OUT / "planted.gds"))
    return "planted.gds", KINDS[1]


def rules(deck):
    import klayout.db as db
    flags = {"maximal": ["--no_density"], "antenna": ["--antenna_only"], "density": ["--density_only"]}[deck]
    gds = glob.glob(f"made/**/{TOP}.gds", recursive=True)[0]
    (OUT / "chip.gds").write_bytes(open(gds, "rb").read())
    tasks = [("chip.gds", TOP), planted()]
    if deck != "density":
        for kind in KINDS:
            (OUT / f"{kind}.gds").write_bytes(open(f"{PDK}/libs.ref/sg13cmos5l_sram/gds/{kind}.gds", "rb").read())
            tasks.append((f"{kind}.gds", kind))
    bad = 0
    for name, top in tasks:
        to = OUT / name.removesuffix(".gds")
        code, log = tool({}, "python3", f"{PDK}/libs.tech/klayout/tech/drc/run_drc.py", f"--path={OUT / name}", f"--topcell={top}",
                         f"--run_dir={to}", *flags)
        chip = db.Layout()
        chip.read(str(OUT / name))
        places = memory_places(chip, chip.cell(top)) if name == "chip.gds" else [chip.cell(top).bbox().to_dtype(chip.dbu)]
        found = sorted(to.glob("**/*.lyrdb"))
        print(f"\n== {name}, exit {code}, {[f.name for f in found]}")
        if not found:
            print(log[-3000:])
            bad += 1
        for report in found:
            rows = errors(report, places)
            if name == "planted.gds" and not rows:
                print("a fault on purpose got past this deck")
                bad += 1
            print(f"{report.name}, {sum(r[0] for r in rows.values())} errors")
            for rule, (count, over, rest) in sorted(rows.items()):
                print(f"| {rule} | {count} | {over} over a memory | {count - over} elsewhere | {' ; '.join(rest)} |")
    return bad


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    what = sys.argv[1]
    bad = rules(what) if what in ("maximal", "antenna", "density") else {"supply": supply, "timing": timing, "limits": limits, "enable": enable, "inputs": inputs}[what]()
    print("FAIL" if bad else "PASS", bad, "faults in", what)
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
