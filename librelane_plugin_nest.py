"""
LibreLane plugin: stop the clock of registers which cannot move.

Synthesis gives each wide register a clock gate of its own, and all of these
gates, as well as every other register, still see a clock on each edge. Our
source names a few signals, such as `awake` for each slot, which are high
whenever any register of their group may move. This step puts one clock gate on
each of these signals in front of its group, for registers and for clock gates.

Logic stays as it is, and formal/equal.py checks a finished netlist against our
source, so a register in a wrong group cannot pass.
"""
import collections
import os
import re

from librelane.common import Path
from librelane.config import Variable
from librelane.state import DesignFormat
from librelane.steps import Step

GATE = "sg13cmos5l_lgcp_1"
CORE, SLOT = r"u_core\.", r"u_core\.slot\[(\d+)\]\.t\."
# one share of each bus belongs to one slot, this wide
BUSES = {"ctxs": 172, "roots": 4, "pcs": 9, "hs": 2, "dw_idx": 5, "cw_idx": 5} | dict.fromkeys(
    ("alive", "run", "rf", "fill", "late", "seen", "taped"), 1)
COUNT = range(30, 47)  # `ago` inside a context
# these move in a slot without a thread, unless our source holds them, first two inside a context
RESTLESS, LOOSE = (19, 20), {"seen", "ckd", "ind", "swap", "w", "woke", "str", "dd", "cd"}
HOST = r"u_host\.(?!sck_s|cs_s|mosi_s).*|miso|h_(?!done|valid|rdata|took|ack).*"


def group(name, restless):
    """signal in front of a register, by name of its output"""
    name = name.strip().lstrip("\\").replace(" ", "")
    bit = int(found[1]) if (found := re.search(r"\[(\d+)\]$", name)) else 0
    slot = None
    if found := re.fullmatch(CORE + r"(\w+)\[\d+\]", name):
        if found[1] in BUSES:
            slot, spot = divmod(bit, BUSES[found[1]])
            if found[1] == "ctxs" and spot in COUNT:
                return f"u_core.slot[{slot}].t.counts"
            if not restless and (found[1] in LOOSE or found[1] == "ctxs" and spot in RESTLESS):
                return None
    elif found := re.fullmatch(SLOT + r"(\w+)(\[\d+\])?", name):
        if found[2] == "ago":
            return f"u_core.slot[{found[1]}].t.counts"
        if found[2] in ("t_was", "t_wide", "t_other") or not restless and found[2] in LOOSE:
            return None
        slot = found[1]
    if slot is not None:
        return f"u_core.slot[{slot}].t.awake"
    if re.match(CORE + r"[wr]p\[", name):
        return "u_core.ends_move"
    if re.match(r"(out_val|out_oe|uo_out|uio_out|uio_oe)\b", name):
        return "u_core.levels_move"
    if re.match(CORE + r"u_tape\.dt\[", name):
        return "u_core.u_tape.dt_moves"
    if re.match(CORE + r"now\[", name) and bit > 3:
        return "u_core.now_moves"
    if re.match(CORE + r"tn\[", name) and bit > 3:
        return "u_core.u_tape.tn_moves"
    if re.fullmatch(HOST, name):
        return "u_host.busy"
    return None


def nest(text, restless=False, least=4):
    """a netlist with these clock gates, and how many registers and gates each of them stops"""
    cells = list(re.finditer(r"^  (sg13cmos5l_\w+)\s+(\\\S+ |\S+)\s*\(\n(.*?)^  \);", text, re.M | re.S))
    after, flops, gates = collections.defaultdict(list), [], {}
    for cell in cells:
        pins = {pin: net.strip() for pin, net in re.findall(r"\.(\w+)\(\s*(.*?)\s*\)(?:,|\n)", cell[3], re.S)}
        if cell[1] == GATE:
            gates[pins["GCLK"]] = cell, pins
        elif "_dfrbp" in cell[1]:
            flops.append((cell, pins))
        elif re.match(r"sg13cmos5l_(inv|buf)_", cell[1]):
            after[pins["A"]].append(pins.get("Y") or pins.get("X"))

    def named(pins):
        spots = [pins[pin] for pin in ("Q", "Q_N") if pins.get(pin)]
        for net in spots:
            if not re.fullmatch(r"_\d+_", net):
                return net
            spots += after[net]
        return spots[0] if spots else "nothing"

    homes, behind, lone = collections.defaultdict(set), collections.defaultdict(list), collections.Counter()
    for cell, pins in flops:
        name = named(pins)
        home = group(name, restless)
        if pins["CLK"] == "clk":
            if home:
                behind[home].append(cell)
            else:
                lone[re.sub(r"\d+", "#", name)] += 1
        else:
            homes[pins["CLK"]].add(home)
    counts = {home: [len(there), 0] for home, there in behind.items()}
    for clock, (cell, pins) in gates.items():
        if len(homes[clock]) == 1 and pins["CLK"] == "clk" and (home := homes[clock].pop()):
            behind[home].append(cell)
            counts.setdefault(home, [0, 0])[1] += 1
    edits, new = [], ""
    for k, (home, there) in enumerate(sorted(behind.items())):
        net = f"\\{home} "
        if f"({net})" not in text:
            raise ValueError(f"no signal {home}")
        if len(there) < least:
            continue
        for cell in there:
            edits.append((cell.start(3), cell.end(3), cell[3].replace(".CLK(clk)", f".CLK(still_{k})")))
        new += f"  wire still_{k};\n  {GATE} stop_{k} (\n    .CLK(clk),\n    .GATE({net}),\n    .GCLK(still_{k})\n  );\n"
    for start, end, pins in sorted(edits, reverse=True):
        text = text[:start] + pins + text[end:]
    at = text.rindex("endmodule")
    return text[:at] + new + text[at:], counts, lone


@Step.factory.register()
class NestClocks(Step):
    id = "Project.NestClocks"
    name = "One Clock Gate in Front of Registers Which Rest Together"
    inputs = [DesignFormat.NETLIST]
    outputs = [DesignFormat.NETLIST]
    config_vars = [Variable("SLOTS_HOLD", bool, "Whether no register at all moves in a slot without a thread.", default=False)]

    def run(self, state_in, **kwargs):
        text, counts, lone = nest(open(state_in[DesignFormat.NETLIST]).read(), self.config["SLOTS_HOLD"])
        for home, (flops, gates) in sorted(counts.items()):
            print(f"{home} stops {flops} registers and {gates} clock gates")
        print("always clocked", sum(lone.values()), ", ".join(f"{n} {name}" for name, n in lone.most_common()))
        path = os.path.join(self.step_dir, f"{self.config['DESIGN_NAME']}.nl.v")
        with open(path, "w") as f:
            f.write(text)
        return {DesignFormat.NETLIST: Path(path)}, {}
